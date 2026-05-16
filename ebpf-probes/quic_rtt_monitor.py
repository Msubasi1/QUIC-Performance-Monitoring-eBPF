#!/usr/bin/env python3

from bcc import BPF
import time
import json
import csv
from datetime import datetime
import sys
import os

# eBPF program with RTT tracking
bpf_program = """
#include <uapi/linux/ptrace.h>

// Packet event for timing analysis
struct packet_event {
    u64 timestamp;
    u32 len;
    u8 direction;  // 0=send, 1=recv
    u16 sport;
    u16 dport;
};

// Flow tracking for RTT estimation
struct flow_key {
    u32 saddr;
    u32 daddr;
    u16 sport;
    u16 dport;
};

struct flow_state {
    u64 last_send_ts;
    u64 last_recv_ts;
    u64 first_packet_ts;
    u32 send_count;
    u32 recv_count;
    u64 total_rtt_ns;
    u32 rtt_samples;
};

BPF_PERF_OUTPUT(events);
BPF_HASH(flows, struct flow_key, struct flow_state);
BPF_HASH(packet_timestamps, u64, u64);  // seq -> timestamp for RTT calc

int trace_udp_send(struct pt_regs *ctx, void *sk, void *msg, size_t len) {
    u64 ts = bpf_ktime_get_ns();
    
    // Send event to userspace
    struct packet_event evt = {};
    evt.timestamp = ts;
    evt.len = len;
    evt.direction = 0;
    events.perf_submit(ctx, &evt, sizeof(evt));
    
    // Store timestamp for RTT calculation
    u64 key = ts;  // Using timestamp as key (simple approach)
    packet_timestamps.update(&key, &ts);
    
    return 0;
}

int trace_udp_recv(struct pt_regs *ctx) {
    u64 ts = bpf_ktime_get_ns();
    
    // Recv event to userspace
    struct packet_event evt = {};
    evt.timestamp = ts;
    evt.len = 0;
    evt.direction = 1;
    events.perf_submit(ctx, &evt, sizeof(evt));
    
    return 0;
}
"""

class RTTMonitor:
    def __init__(self, test_name="rtt_test", duration=30, output_dir="../results"):
        self.test_name = test_name
        self.duration = duration
        self.output_dir = output_dir
        self.b = None
        self.start_time = None
        
        # Tracking data
        self.send_events = []
        self.recv_events = []
        self.rtt_samples = []
        self.handshake_complete = False
        self.handshake_time = None
        
    def packet_callback(self, cpu, data, size):
        event = self.b["events"].event(data)
        
        if event.direction == 0:  # Send
            self.send_events.append({
                'timestamp': event.timestamp,
                'length': event.len,
                'relative_time': (event.timestamp - self.start_time) / 1e9
            })
        else:  # Recv
            self.recv_events.append({
                'timestamp': event.timestamp,
                'relative_time': (event.timestamp - self.start_time) / 1e9
            })
            
            # Calculate RTT (simple approach: time between last send and this recv)
            if self.send_events:
                last_send = self.send_events[-1]['timestamp']
                rtt_ns = event.timestamp - last_send
                if rtt_ns > 0 and rtt_ns < 1e9:  # Valid RTT (< 1 second)
                    rtt_ms = rtt_ns / 1e6
                    self.rtt_samples.append({
                        'rtt_ms': rtt_ms,
                        'timestamp': event.timestamp
                    })
                    
                    # Detect handshake completion (first few RTT samples)
                    if not self.handshake_complete and len(self.rtt_samples) >= 3:
                        self.handshake_complete = True
                        self.handshake_time = (event.timestamp - self.start_time) / 1e9
        
    def load(self):
        print(f"Loading eBPF program for RTT monitoring...")
        self.b = BPF(text=bpf_program)
        self.b.attach_kprobe(event="udp_sendmsg", fn_name="trace_udp_send")
        self.b.attach_kprobe(event="udp_recvmsg", fn_name="trace_udp_recv")
        self.b["events"].open_perf_buffer(self.packet_callback)
        print("eBPF attached\n")
        
    def collect(self):
        print(f"Collecting RTT data for {self.duration} seconds...")
        print("Start your QUIC client/server now!\n")
        
        self.start_time = time.time_ns()
        end_time = time.time() + self.duration
        
        while time.time() < end_time:
            self.b.perf_buffer_poll(timeout=100)
            remaining = int(end_time - time.time())
            
            avg_rtt = sum(s['rtt_ms'] for s in self.rtt_samples) / len(self.rtt_samples) if self.rtt_samples else 0
            
            print(f"Time: {remaining}s | Send: {len(self.send_events)} | Recv: {len(self.recv_events)} | RTT: {avg_rtt:.2f}ms", end='\r')
            
        print(f"\n\ncollection completed")
        
    def analyze(self):
        results = {
            'test_name': self.test_name,
            'timestamp': datetime.now().isoformat(),
            'duration': self.duration,
            'packets': {
                'send_count': len(self.send_events),
                'recv_count': len(self.recv_events),
                'total': len(self.send_events) + len(self.recv_events)
            },
            'rtt': {},
            'handshake': {},
            'timing': {}
        }
        
        # RTT analysis
        if self.rtt_samples:
            rtt_values = [s['rtt_ms'] for s in self.rtt_samples]
            results['rtt'] = {
                'samples': len(rtt_values),
                'min_ms': min(rtt_values),
                'max_ms': max(rtt_values),
                'avg_ms': sum(rtt_values) / len(rtt_values),
                'median_ms': sorted(rtt_values)[len(rtt_values)//2]
            }
        
        # Handshake analysis
        if self.handshake_complete:
            results['handshake'] = {
                'completed': True,
                'time_seconds': self.handshake_time
            }
        else:
            results['handshake'] = {
                'completed': False
            }
        
        # Timing analysis
        if self.send_events:
            send_times = [e['relative_time'] for e in self.send_events]
            results['timing'] = {
                'first_packet': min(send_times),
                'last_packet': max(send_times),
                'duration': max(send_times) - min(send_times)
            }
        
        # Calculate throughput
        if self.send_events:
            total_bytes = sum(e['length'] for e in self.send_events)
            duration_s = results['timing']['duration']
            if duration_s > 0:
                results['throughput'] = {
                    'bytes': total_bytes,
                    'mbps': (total_bytes * 8) / duration_s / 1e6
                }
        
        return results
    
    def save_detailed_csv(self, results):
        # Save RTT samples
        if self.rtt_samples:
            filename = f"{self.output_dir}/rtt_samples_{self.test_name}.csv"
            with open(filename, 'w', newline='') as f:
                writer = csv.writer(f)
                writer.writerow(['Timestamp', 'RTT (ms)'])
                for sample in self.rtt_samples:
                    writer.writerow([sample['timestamp'], sample['rtt_ms']])
            print(f"rrt saved: {filename}")
        
        # Save packet timeline
        filename = f"{self.output_dir}/packet_timeline_{self.test_name}.csv"
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Time (s)', 'Direction', 'Length'])
            
            for evt in self.send_events:
                writer.writerow([evt['relative_time'], 'send', evt['length']])
            for evt in self.recv_events:
                writer.writerow([evt['relative_time'], 'recv', 0])
                
        print(f"packet timeline saved: {filename}")
        
    def save_json(self, results):
        filename = f"{self.output_dir}/rtt_results_{self.test_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2)
        print(f"results saved: {filename}")
        
    def print_summary(self, results):
        print("\n" + "="*80)
        print(f"RTT ANALYSIS: {results['test_name']}")
        print("="*80)
        
        print(f"\n PACKETS:")
        print(f"  Send:  {results['packets']['send_count']}")
        print(f"  Recv:  {results['packets']['recv_count']}")
        print(f"  Total: {results['packets']['total']}")
        
        if results['rtt']:
            print(f"\n RTT STATISTICS:")
            print(f"  Samples:  {results['rtt']['samples']}")
            print(f"  Min:      {results['rtt']['min_ms']:.2f} ms")
            print(f"  Max:      {results['rtt']['max_ms']:.2f} ms")
            print(f"  Average:  {results['rtt']['avg_ms']:.2f} ms")
            print(f"  Median:   {results['rtt']['median_ms']:.2f} ms")
        
        if results['handshake']['completed']:
            print(f"\nHANDSHAKE:")
            print(f"  Completed: ")
            print(f"  Time:      {results['handshake']['time_seconds']:.3f} seconds")
        
        if 'throughput' in results:
            print(f"\nTHROUGHPUT:")
            print(f"  Total:     {results['throughput']['bytes']:,} bytes")
            print(f"  Speed:     {results['throughput']['mbps']:.3f} Mbps")
        
        print("="*80)

def main():
    if '--help' in sys.argv:
        print("QUIC RTT Monitor")
        print("\nUsage:")
        print("  sudo python3 quic_rtt_monitor.py [test_name] [duration] [output_dir]")
        print("\nExamples:")
        print("  sudo python3 quic_rtt_monitor.py baseline 30")
        print("  sudo python3 quic_rtt_monitor.py high_latency 30 ../results/run_001")
        sys.exit(0)
        
    test_name = sys.argv[1] if len(sys.argv) > 1 else "rtt_test"
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    output_dir = sys.argv[3] if len(sys.argv) > 3 else "../results"
    
    monitor = RTTMonitor(test_name, duration, output_dir)
    
    try:
        monitor.load()
        monitor.collect()
        results = monitor.analyze()
        monitor.print_summary(results)
        monitor.save_json(results)
        monitor.save_detailed_csv(results)
        
    except KeyboardInterrupt:
        print("\n\nCollection interrupted!")
        if monitor.start_time:
            results = monitor.analyze()
            monitor.print_summary(results)
            monitor.save_json(results)
            monitor.save_detailed_csv(results)
    except Exception as e:
        print(f"\nError: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)

if __name__ == "__main__":
    main()
