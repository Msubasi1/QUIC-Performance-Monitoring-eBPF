#!/usr/bin/env python3

from bcc import BPF
import time
import signal
import sys
from datetime import datetime

# eBPF program
bpf_program = """
#include <uapi/linux/ptrace.h>

// Metrics structure
struct metrics {
    u64 packet_count;
    u64 total_bytes;
    u64 timestamp_first;
    u64 timestamp_last;
};

BPF_HASH(quic_metrics, u32, struct metrics);

int trace_udp_send(struct pt_regs *ctx, void *sk, void *msg, size_t len) {
    u32 key = 0;
    struct metrics zero = {};
    struct metrics *m;
    
    m = quic_metrics.lookup_or_try_init(&key, &zero);
    if (m) {
        u64 ts = bpf_ktime_get_ns();
        
        if (m->packet_count == 0) {
            m->timestamp_first = ts;
        }
        
        m->packet_count++;
        m->total_bytes += len;
        m->timestamp_last = ts;
    }
    
    return 0;
}

int trace_udp_recv(struct pt_regs *ctx) {
    u32 key = 1;
    struct metrics zero = {};
    struct metrics *m;
    
    m = quic_metrics.lookup_or_try_init(&key, &zero);
    if (m) {
        u64 ts = bpf_ktime_get_ns();
        
        if (m->packet_count == 0) {
            m->timestamp_first = ts;
        }
        
        m->packet_count++;
        m->timestamp_last = ts;
    }
    
    return 0;
}
"""

class QUICMonitor:
    def __init__(self):
        self.b = None
        self.start_time = time.time()
        
    def load(self):
        print("Loading eBPF program...")
        self.b = BPF(text=bpf_program)
        
        # Attach probes
        self.b.attach_kprobe(event="udp_sendmsg", fn_name="trace_udp_send")
        self.b.attach_kprobe(event="udp_recvmsg", fn_name="trace_udp_recv")
        
        print("eBPF probes attached\n")
        
    def print_header(self):
        print("="*80)
        print("QUIC Performance Monitor")
        print("="*80)
        print(f"Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("Monitoring UDP traffic (QUIC runs over UDP)")
        print("\nPress Ctrl+C to stop and see final statistics\n")
        print("-"*80)
        
    def get_metrics(self):
        metrics_table = self.b.get_table("quic_metrics")
        
        send_metrics = None
        recv_metrics = None
        
        for k, v in metrics_table.items():
            if k.value == 0:  # Send metrics
                send_metrics = v
            elif k.value == 1:  # Recv metrics
                recv_metrics = v
                
        return send_metrics, recv_metrics
        
    def print_stats(self):
        send_m, recv_m = self.get_metrics()
        
        print("\n" + "="*80)
        print("STATISTICS")
        print("="*80)
        
        runtime = time.time() - self.start_time
        print(f"Runtime: {runtime:.2f} seconds\n")
        
        # Send statistics
        if send_m and send_m.packet_count > 0:
            print(" Metrics:")
            print(f"  Packets sent:     {send_m.packet_count}")
            print(f"  Total bytes sent: {send_m.total_bytes:,} bytes")
            print(f"  Average size:     {send_m.total_bytes/send_m.packet_count:.2f} bytes")
            
            duration_ns = send_m.timestamp_last - send_m.timestamp_first
            duration_s = duration_ns / 1e9
            if duration_s > 0:
                pps = send_m.packet_count / duration_s
                throughput = (send_m.total_bytes * 8) / duration_s / 1e6  # Mbps
                print(f"  Packets/sec:      {pps:.2f}")
                print(f"  Throughput:       {throughput:.2f} Mbps")
        else:
            print("SEND Metrics: No packets sent")
            
        print()
        
        # Receive statistics
        if recv_m and recv_m.packet_count > 0:
            print(" RECEIVE Metrics:")
            print(f"  Packets received: {recv_m.packet_count}")
            
            duration_ns = recv_m.timestamp_last - recv_m.timestamp_first
            duration_s = duration_ns / 1e9
            if duration_s > 0:
                pps = recv_m.packet_count / duration_s
                print(f"  Packets/sec:      {pps:.2f}")
        else:
            print("RECEIVE Metrics: No packets received")
            
        print("="*80)
        
    def run(self):
        self.print_header()
        
        try:
            while True:
                time.sleep(2)
                
                # Print live update
                send_m, recv_m = self.get_metrics()
                
                send_count = send_m.packet_count if send_m else 0
                recv_count = recv_m.packet_count if recv_m else 0
                total_bytes = send_m.total_bytes if send_m else 0
                
                timestamp = datetime.now().strftime('%H:%M:%S')
                print(f"[{timestamp}] Sent: {send_count:6} pkts | Recv: {recv_count:6} pkts | Bytes: {total_bytes:10} ", end='\r')
                
        except KeyboardInterrupt:
            print("\n\nStopping monitor...")
            self.print_stats()

def main():
    monitor = QUICMonitor()
    
    try:
        monitor.load()
        monitor.run()
    except Exception as e:
        print(f"\n Error: {e}")
        print("\nMake sure you're running with sudo!")
        sys.exit(1)

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--help":
        print("Usage: sudo python3 quic_monitor.py")
        print("\nMonitors QUIC traffic by tracking UDP packets")
        print("Run QUIC client/server in other terminals to see metrics")
        sys.exit(0)
        
    main()
