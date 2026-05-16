#!/usr/bin/env python3

from bcc import BPF
import time
import signal
import sys

# Minimal eBPF program - only count function calls
bpf_program = """
#include <uapi/linux/ptrace.h>

BPF_HASH(stats, u32, u64);

int trace_udp(struct pt_regs *ctx) {
    u32 key = 0;
    u64 zero = 0;
    u64 *val = stats.lookup_or_init(&key, &zero);
    if (val) {
        (*val)++;
    }
    return 0;
}
"""

def print_header():
    print("\n" + "="*60)
    print("Minimal UDP Monitor - Function Call Counter")
    print("="*60)
    print("\nMonitoring udp_sendmsg() calls...")
    print("Press Ctrl+C to see statistics\n")

def print_stats(b):
    print("\n" + "="*60)
    print("Statistics")
    print("="*60)
    stats = b.get_table("stats")
    total = 0
    for k, v in stats.items():
        total = v.value
        print(f"Total udp_sendmsg() calls: {total}")
    if total == 0:
        print("No UDP packets detected yet.")
    print("="*60)

def signal_handler(sig, frame, b):
    print("\n\nStopping monitor...")
    print_stats(b)
    sys.exit(0)

if __name__ == "__main__":
    print("Loading eBPF program...")
    
    try:
        # Load BPF program
        b = BPF(text=bpf_program)
        
        # Attach to UDP send function
        b.attach_kprobe(event="udp_sendmsg", fn_name="trace_udp")
        
        # Register signal handler
        signal.signal(signal.SIGINT, lambda s, f: signal_handler(s, f, b))
        
        print_header()
        
        # Print stats every 3 seconds
        while True:
            time.sleep(3)
            stats = b.get_table("stats")
            for k, v in stats.items():
                print(f"[{time.strftime('%H:%M:%S')}] UDP packets: {v.value}", end="\r")
                
    except Exception as e:
        print(f"\nError: {e}")
        print("\nTrying alternative approach with bpftrace...")
        print("Run this command instead:")
        print("  sudo bpftrace -e 'kprobe:udp_sendmsg { @count++; }'")
        sys.exit(1)
