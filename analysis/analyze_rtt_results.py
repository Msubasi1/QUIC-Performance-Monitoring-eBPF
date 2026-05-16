#!/usr/bin/env python3

import json
import glob
import pandas as pd
import matplotlib.pyplot as plt
import sys
import os

def load_rtt_results(results_dir):
    """Load all RTT result files"""
    json_pattern = os.path.join(results_dir, "rtt_results_*.json")
    json_files = glob.glob(json_pattern)
    
    if not json_files:
        print(f"No RTT result files found in {results_dir}")
        return None
        
    print(f"Found {len(json_files)} RTT result files")
    
    results = []
    for f in json_files:
        with open(f, 'r') as file:
            data = json.load(file)
            results.append(data)
            
    return results

def create_rtt_comparison(results, output_dir):
    """Plot RTT comparison across tests"""
    test_names = []
    avg_rtts = []
    min_rtts = []
    max_rtts = []
    median_rtts = []
    
    for r in results:
        if 'rtt' in r and r['rtt']:
            test_names.append(r['test_name'])
            avg_rtts.append(r['rtt']['avg_ms'])
            min_rtts.append(r['rtt']['min_ms'])
            max_rtts.append(r['rtt']['max_ms'])
            median_rtts.append(r['rtt']['median_ms'])
    
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Average RTT
    axes[0, 0].bar(test_names, avg_rtts, color='steelblue')
    axes[0, 0].set_title('Average RTT')
    axes[0, 0].set_ylabel('RTT (ms)')
    axes[0, 0].tick_params(axis='x', rotation=45)
    
    # Min/Max RTT
    x = range(len(test_names))
    axes[0, 1].bar(x, max_rtts, label='Max', alpha=0.7)
    axes[0, 1].bar(x, min_rtts, label='Min', alpha=0.7)
    axes[0, 1].set_xticks(x)
    axes[0, 1].set_xticklabels(test_names, rotation=45)
    axes[0, 1].set_title('Min/Max RTT Range')
    axes[0, 1].set_ylabel('RTT (ms)')
    axes[0, 1].legend()
    
    # Median RTT
    axes[1, 0].bar(test_names, median_rtts, color='coral')
    axes[1, 0].set_title('Median RTT (More Reliable)')
    axes[1, 0].set_ylabel('RTT (ms)')
    axes[1, 0].tick_params(axis='x', rotation=45)
    
    # RTT Comparison: Avg vs Median
    width = 0.35
    x = range(len(test_names))
    axes[1, 1].bar([i - width/2 for i in x], avg_rtts, width, label='Average')
    axes[1, 1].bar([i + width/2 for i in x], median_rtts, width, label='Median')
    axes[1, 1].set_xticks(x)
    axes[1, 1].set_xticklabels(test_names, rotation=45)
    axes[1, 1].set_title('Average vs Median RTT')
    axes[1, 1].set_ylabel('RTT (ms)')
    axes[1, 1].legend()
    
    plt.tight_layout()
    
    output_path = os.path.join(output_dir, 'rtt_comparison.png')
    plt.savefig(output_path)
    print(f"Saved: {output_path}")
    plt.close()

def create_handshake_analysis(results, output_dir):
    """Plot handshake time comparison"""
    test_names = []
    handshake_times = []
    
    for r in results:
        if 'handshake' in r and r['handshake'].get('completed'):
            hs_time = r['handshake'].get('time_seconds', 0)
            # Only include positive, reasonable values
            if hs_time > 0 and hs_time < 10:
                test_names.append(r['test_name'])
                handshake_times.append(hs_time * 1000)  # Convert to ms
    
    if not test_names:
        print(" No valid handshake data available")
        return
    
    plt.figure(figsize=(10, 6))
    plt.bar(test_names, handshake_times, color='mediumseagreen')
    plt.xlabel('Test Scenario')
    plt.ylabel('Handshake Time (ms)')
    plt.title('QUIC Handshake Duration')
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    
    output_path = os.path.join(output_dir, 'handshake_comparison.png')
    plt.savefig(output_path)
    print(f"Saved: {output_path}")
    plt.close()

def generate_rtt_report(results, output_dir):
    """Generate RTT analysis report"""
    report = []
    report.append("="*80)
    report.append("RTT ANALYSIS REPORT")
    report.append("="*80)
    report.append("")
    report.append(f"Total Tests: {len(results)}")
    report.append("")
    
    # RTT Summary Table
    report.append("RTT STATISTICS SUMMARY:")
    report.append("-"*80)
    report.append(f"{'Test':<20} {'Samples':<10} {'Min (ms)':<12} {'Avg (ms)':<12} {'Median (ms)':<12} {'Max (ms)':<12}")
    report.append("-"*80)
    
    baseline_rtt = None
    
    for r in results:
        if 'rtt' in r and r['rtt']:
            rtt = r['rtt']
            report.append(f"{r['test_name']:<20} {rtt['samples']:<10} {rtt['min_ms']:<12.3f} {rtt['avg_ms']:<12.3f} {rtt['median_ms']:<12.3f} {rtt['max_ms']:<12.3f}")
            
            if r['test_name'] == 'baseline':
                baseline_rtt = rtt['avg_ms']
    
    report.append("")
    
    # RTT Impact Analysis
    if baseline_rtt:
        report.append("RTT IMPACT ANALYSIS (vs Baseline):")
        report.append("-"*80)
        
        for r in results:
            if r['test_name'] != 'baseline' and 'rtt' in r and r['rtt']:
                test_rtt = r['rtt']['avg_ms']
                increase = ((test_rtt - baseline_rtt) / baseline_rtt) * 100
                report.append(f"{r['test_name']:<20} RTT increase: {increase:+.1f}%")
        
        report.append("")
    
    # Handshake Analysis
    report.append("HANDSHAKE ANALYSIS:")
    report.append("-"*80)
    
    for r in results:
        if 'handshake' in r:
            if r['handshake'].get('completed'):
                hs_time = r['handshake'].get('time_seconds', 0)
                if hs_time > 0 and hs_time < 10:
                    report.append(f"{r['test_name']:<20} Handshake: {hs_time*1000:.2f} ms")
            else:
                report.append(f"{r['test_name']:<20} Handshake: Not detected")
    
    report.append("")
    
    # Key Findings
    report.append("KEY FINDINGS:")
    report.append("-"*80)
    
    # Find test with highest RTT
    if results:
        max_rtt_test = max((r for r in results if 'rtt' in r and r['rtt']), 
                          key=lambda x: x['rtt']['avg_ms'])
        report.append(f"highest RTT: {max_rtt_test['test_name']} ({max_rtt_test['rtt']['avg_ms']:.3f} ms)")
        
        min_rtt_test = min((r for r in results if 'rtt' in r and r['rtt']), 
                          key=lambda x: x['rtt']['avg_ms'])
        report.append(f"lowest RTT: {min_rtt_test['test_name']} ({min_rtt_test['rtt']['avg_ms']:.3f} ms)")
    
    report.append("="*80)
    
    report_text = "\n".join(report)
    
    # Print to console
    print("\n" + report_text)
    
    # Save to file
    report_path = os.path.join(output_dir, 'rtt_analysis_report.txt')
    with open(report_path, 'w') as f:
        f.write(report_text)
    print(f"\naved: {report_path}")

def main():
    if len(sys.argv) < 2 or '--help' in sys.argv:
        print("RTT Analysis Tool")
        print("\nUsage:")
        print("  python3 analyze_rtt_results.py <results_directory>")
        print("\nExample:")
        print("  python3 analyze_rtt_results.py ../results/rtt_run_20251123_140000")
        sys.exit(0)
    
    results_dir = sys.argv[1]
    
    # If results_dir is just ../results, find latest rtt_run_* directory
    if os.path.basename(results_dir) == 'results':
        run_dirs = glob.glob(os.path.join(results_dir, 'rtt_run_*'))
        if run_dirs:
            results_dir = max(run_dirs, key=os.path.getmtime)
            print(f"Using latest RTT run directory: {results_dir}")
        else:
            print("No rtt_run_* directories found in results/")
            sys.exit(1)
    
    if not os.path.exists(results_dir):
        print(f"Error: Directory not found: {results_dir}")
        sys.exit(1)
    
    print(f"Loading RTT results from {results_dir}...")
    results = load_rtt_results(results_dir)
    
    if not results:
        return
    
    print(f"Analyzing {len(results)} RTT test results...\n")
    
    # Generate visualizations
    print("Generating charts...")
    create_rtt_comparison(results, results_dir)
    create_handshake_analysis(results, results_dir)
    
    # Generate report
    generate_rtt_report(results, results_dir)
    
    print("\n" + "="*80)
    print("RTT Analysis complete!")
    print("="*80)
    print(f"\nAll output files saved in: {results_dir}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
