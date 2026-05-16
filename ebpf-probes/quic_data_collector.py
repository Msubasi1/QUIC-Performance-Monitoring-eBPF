#!/usr/bin/env python3

from bcc import BPF
import time
import csv
import json
from datetime import datetime
import sys

# eBPF program with detailed metrics
bpf_program = """
#include <uapi/linux/ptrace.h>

struct packet_event {
    u64 timestamp;
    u32 len;
    u8 direction;  // 0=send, 1=recv
};

struct flow_metrics {
    u64 packet_count;
    u64 total_bytes;
    u64 timestamp_first;
    u64 timestamp_last;
    u64 timestamp_prev;  // For RTT estimation
};

BPF_PERF_OUTPUT(events);
BPF_HASH(send_metrics, u32, struct flow_metrics);
BPF_HASH(recv_metrics, u32, struct flow_metrics);

int trace_udp_send(struct pt_regs *ctx, void *sk, void *msg, size_t len) {
    u32 key = 0;
    struct flow_metrics zero = {};
    struct flow_metrics *m;
    
    m = send_metrics.lookup_or_try_init(&key, &zero);
    if (m) {
        u64 ts = bpf_ktime_get_ns();
        
        if (m->packet_count == 0) {
            m->timestamp_first = ts;
        }
        
        m->timestamp_prev = m->timestamp_last;
        m->packet_count++;
        m->total_bytes += len;
        m->timestamp_last = ts;
        
        // Send event to userspace
        struct packet_event evt = {};
        evt.timestamp = ts;
        evt.len = len;
        evt.direction = 0;
        events.perf_submit(ctx, &evt, sizeof(evt));
    }
    
    return 0;
}

int trace_udp_recv(struct pt_regs *ctx) {
    u32 key = 0;
    struct flow_metrics zero = {};
    struct flow_metrics *m;
    
    m = recv_metrics.lookup_or_try_init(&key, &zero);
    if (m) {
        u64 ts = bpf_ktime_get_ns();
        
        if (m->packet_count == 0) {
            m->timestamp_first = ts;
        }
        
        m->timestamp_prev = m->timestamp_last;
        m->packet_count++;
        m->timestamp_last = ts;
        
        // Send event to userspace
        struct packet_event evt = {};
        evt.timestamp = ts;
        evt.len = 0;
        evt.direction = 1;
        events.perf_submit(ctx, &evt, sizeof(evt));
    }
    
    return 0;
}
"""

class QUICDataCollector:
    def __init__(self, test_name="default", duration=30, output_dir="."):
        self.test_name = test_name
        self.duration = duration
        self.output_dir = output_dir
        self.b = None
        self.start_time = None
        self.packet_events = []
        
    def packet_callback(self, cpu, data, size):
        event = self.b["events"].event(data)
        self.packet_events.append({
            'timestamp': event.timestamp,
            'length': event.len,
            'direction': 'send' if event.direction == 0 else 'recv'
        })
        
    def load(self):
        print(f"Loading eBPF program for test: {self.test_name}")
        self.b = BPF(text=bpf_program)
        self.b.attach_kprobe(event="udp_sendmsg", fn_name="trace_udp_send")
        self.b.attach_kprobe(event="udp_recvmsg", fn_name="trace_udp_recv")
        self.b["events"].open_perf_buffer(self.packet_callback)
        print("eBPF probes attached\n")
        
    def collect(self):
        print(f"Collecting data for {self.duration} seconds...")
        print("Start your QUIC client/server now!\n")
        
        self.start_time = time.time()
        end_time = self.start_time + self.duration
        
        while time.time() < end_time:
            self.b.perf_buffer_poll(timeout=100)
            remaining = int(end_time - time.time())
            print(f"Time remaining: {remaining}s | Events: {len(self.packet_events)}", end='\r')
            
        print(f"\n\nCollected captured {len(self.packet_events)} events")
        
    def analyze(self):
        send_table = self.b.get_table("send_metrics")
        recv_table = self.b.get_table("recv_metrics")
        
        send_m = None
        recv_m = None
        
        for k, v in send_table.items():
            send_m = v
        for k, v in recv_table.items():
            recv_m = v
            
        results = {
            'test_name': self.test_name,
            'timestamp': datetime.now().isoformat(),
            'duration': self.duration,
            'send': {},
            'recv': {},
            'overall': {}
        }
        
        # Send metrics
        if send_m and send_m.packet_count > 0:
            duration_ns = send_m.timestamp_last - send_m.timestamp_first
            duration_s = duration_ns / 1e9
            
            results['send'] = {
                'packet_count': send_m.packet_count,
                'total_bytes': send_m.total_bytes,
                'avg_packet_size': send_m.total_bytes / send_m.packet_count,
                'duration_s': duration_s,
                'packets_per_sec': send_m.packet_count / duration_s if duration_s > 0 else 0,
                'throughput_mbps': (send_m.total_bytes * 8) / duration_s / 1e6 if duration_s > 0 else 0
            }
        
        # Recv metrics
        if recv_m and recv_m.packet_count > 0:
            duration_ns = recv_m.timestamp_last - recv_m.timestamp_first
            duration_s = duration_ns / 1e9
            
            results['recv'] = {
                'packet_count': recv_m.packet_count,
                'duration_s': duration_s,
                'packets_per_sec': recv_m.packet_count / duration_s if duration_s > 0 else 0
            }
        
        # Overall metrics
        total_packets = results['send'].get('packet_count', 0) + results['recv'].get('packet_count', 0)
        results['overall'] = {
            'total_packets': total_packets,
            'send_recv_ratio': results['send'].get('packet_count', 0) / results['recv'].get('packet_count', 1)
        }
        
        return results
        
    def save_json(self, results, filename=None):
        if filename is None:
            filename = f"{self.output_dir}/quic_results_{self.test_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            
        with open(filename, 'w') as f:
            json.dump(results, f, indent=2)
            
        print(f"\nResults saved to: {filename}")
        
    def save_csv(self, results, filename=None):
        if filename is None:
            filename = f"{self.output_dir}/quic_results_{self.test_name}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
            
        with open(filename, 'w', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(['Metric', 'Value'])
            
            writer.writerow(['Test Name', results['test_name']])
            writer.writerow(['Timestamp', results['timestamp']])
            writer.writerow(['Duration (s)', results['duration']])
            writer.writerow(['', ''])
            
            writer.writerow(['SEND METRICS', ''])
            for key, value in results['send'].items():
                writer.writerow([key, value])
            writer.writerow(['', ''])
            
            writer.writerow(['RECEIVE METRICS', ''])
            for key, value in results['recv'].items():
                writer.writerow([key, value])
            writer.writerow(['', ''])
            
            writer.writerow(['OVERALL METRICS', ''])
            for key, value in results['overall'].items():
                writer.writerow([key, value])
                
        print(f"Results saved to: {filename}")
        
    def print_summary(self, results):
        print("\n" + "="*80)
        print(f"TEST RESULTS: {results['test_name']}")
        print("="*80)
        
        if results['send']:
            print("\nsEND:")
            print(f"  Packets:     {results['send']['packet_count']}")
            print(f"  Bytes:       {results['send']['total_bytes']:,}")
            print(f"  Avg size:    {results['send']['avg_packet_size']:.2f} bytes")
            print(f"  Throughput:  {results['send']['throughput_mbps']:.2f} Mbps")
            print(f"  Packets/sec: {results['send']['packets_per_sec']:.2f}")
            
        if results['recv']:
            print("\nRECEIVE:")
            print(f"  Packets:     {results['recv']['packet_count']}")
            print(f"  Packets/sec: {results['recv']['packets_per_sec']:.2f}")
            
        print("\nOVERALL:")
        print(f"  Total packets:    {results['overall']['total_packets']}")
        print(f"  Send/Recv ratio:  {results['overall']['send_recv_ratio']:.2f}")
        print("="*80)

def main():
    if '--help' in sys.argv:
        print("QUIC Data Collector")
        print("\nUsage:")
        print("  sudo python3 quic_data_collector.py [test_name] [duration] [output_dir]")
        print("\nExamples:")
        print("  sudo python3 quic_data_collector.py baseline 30")
        print("  sudo python3 quic_data_collector.py baseline 30 ../results/run_001")
        print("\nDefault: test_name='default', duration=30, output_dir='../results'")
        sys.exit(0)
        
    test_name = sys.argv[1] if len(sys.argv) > 1 else "default"
    duration = int(sys.argv[2]) if len(sys.argv) > 2 else 30
    output_dir = sys.argv[3] if len(sys.argv) > 3 else "../results"
    
    collector = QUICDataCollector(test_name, duration, output_dir)
    
    try:
        collector.load()
        collector.collect()
        results = collector.analyze()
        collector.print_summary(results)
        collector.save_json(results)
        collector.save_csv(results)
        
    except KeyboardInterrupt:
        print("\n\nCollection interrupted!")
        if collector.start_time:
            results = collector.analyze()
            collector.print_summary(results)
            collector.save_json(results)
            collector.save_csv(results)
    except Exception as e:
        print(f"\nError: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
