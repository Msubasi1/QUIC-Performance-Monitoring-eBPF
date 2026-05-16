#!/usr/bin/env python3

import json
import glob
import pandas as pd
import matplotlib.pyplot as plt
from pathlib import Path
import sys
import os

def load_all_results(results_dir):
    """Load all JSON result files from specified directory"""
    json_pattern = os.path.join(results_dir, "quic_results_*.json")
    json_files = glob.glob(json_pattern)
    
    if not json_files:
        print(f"No result files found in {results_dir}")
        return None
        
    print(f"Found {len(json_files)} result files in {results_dir}")
    
    results = []
    for f in json_files:
        with open(f, 'r') as file:
            data = json.load(file)
            results.append(data)
            
    return results

def create_comparison_table(results):
    """Create a comparison table"""
    
    data = []
    for r in results:
        row = {
            'Test': r['test_name'],
            'Total Packets': r['overall']['total_packets'],
            'Send Packets': r['send'].get('packet_count', 0),
            'Recv Packets': r['recv'].get('packet_count', 0),
            'Total Bytes': r['send'].get('total_bytes', 0),
            'Avg Packet Size': r['send'].get('avg_packet_size', 0),
            'Throughput (Mbps)': r['send'].get('throughput_mbps', 0),
            'Send PPS': r['send'].get('packets_per_sec', 0),
            'Recv PPS': r['recv'].get('packets_per_sec', 0),
            'Send/Recv Ratio': r['overall']['send_recv_ratio']
        }
        data.append(row)
        
    df = pd.DataFrame(data)
    return df

def plot_throughput_comparison(df, output_dir):
    """Plot throughput comparison"""
    plt.figure(figsize=(10, 6))
    plt.bar(df['Test'], df['Throughput (Mbps)'])
    plt.xlabel('Test Scenario')
    plt.ylabel('Throughput (Mbps)')
    plt.title('QUIC Throughput Comparison')
    plt.xticks(rotation=45, ha='right')
    plt.tight_layout()
    
    output_path = os.path.join(output_dir, 'throughput_comparison.png')
    plt.savefig(output_path)
    print(f"Saved: {output_path}")
    plt.close()

def plot_packet_metrics(df, output_dir):
    """Plot packet-related metrics"""
    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    
    # Total packets
    axes[0, 0].bar(df['Test'], df['Total Packets'])
    axes[0, 0].set_title('Total Packets')
    axes[0, 0].tick_params(axis='x', rotation=45)
    
    # Average packet size
    axes[0, 1].bar(df['Test'], df['Avg Packet Size'])
    axes[0, 1].set_title('Average Packet Size (bytes)')
    axes[0, 1].tick_params(axis='x', rotation=45)
    
    # Packets per second
    axes[1, 0].bar(df['Test'], df['Send PPS'], label='Send')
    axes[1, 0].bar(df['Test'], df['Recv PPS'], label='Recv', alpha=0.7)
    axes[1, 0].set_title('Packets Per Second')
    axes[1, 0].legend()
    axes[1, 0].tick_params(axis='x', rotation=45)
    
    # Send/Recv ratio
    axes[1, 1].bar(df['Test'], df['Send/Recv Ratio'])
    axes[1, 1].set_title('Send/Recv Ratio')
    axes[1, 1].tick_params(axis='x', rotation=45)
    axes[1, 1].axhline(y=1.0, color='r', linestyle='--', label='1:1 ratio')
    axes[1, 1].legend()
    
    plt.tight_layout()
    
    output_path = os.path.join(output_dir, 'packet_metrics.png')
    plt.savefig(output_path)
    print(f"Saved: {output_path}")
    plt.close()

def generate_report(df, output_dir):
    """Generate text report"""
    report = []
    report.append("="*80)
    report.append("QUIC PERFORMANCE TEST REPORT")
    report.append("="*80)
    report.append("")
    report.append(f"Results Directory: {output_dir}")
    report.append(f"Total Tests: {len(df)}")
    report.append("")
    
    report.append("SUMMARY TABLE:")
    report.append("-"*80)
    report.append(df.to_string(index=False))
    report.append("")
    
    report.append("KEY FINDINGS:")
    report.append("-"*80)
    
    # Best throughput
    best_throughput = df.loc[df['Throughput (Mbps)'].idxmax()]
    report.append(f"Best Throughput: {best_throughput['Test']} ({best_throughput['Throughput (Mbps)']:.3f} Mbps)")
    
    # Most packets
    most_packets = df.loc[df['Total Packets'].idxmax()]
    report.append(f"Most Packets: {most_packets['Test']} ({int(most_packets['Total Packets'])} packets)")
    
    # Baseline comparison
    baseline = df[df['Test'] == 'baseline']
    if not baseline.empty:
        report.append("")
        report.append("BASELINE METRICS:")
        report.append(f"  Throughput: {baseline['Throughput (Mbps)'].values[0]:.3f} Mbps")
        report.append(f"  Total Packets: {int(baseline['Total Packets'].values[0])}")
        report.append(f"  Avg Packet Size: {baseline['Avg Packet Size'].values[0]:.2f} bytes")
        
        # Performance degradation analysis
        if len(df) > 1:
            report.append("")
            report.append("PERFORMANCE IMPACT:")
            baseline_throughput = baseline['Throughput (Mbps)'].values[0]
            
            for _, row in df.iterrows():
                if row['Test'] != 'baseline':
                    degradation = ((baseline_throughput - row['Throughput (Mbps)']) / baseline_throughput) * 100
                    report.append(f"  {row['Test']}: {degradation:+.1f}% vs baseline")
    
    report.append("="*80)
    
    report_text = "\n".join(report)
    
    # Print to console
    print("\n" + report_text)
    
    # Save to file
    report_path = os.path.join(output_dir, 'performance_report.txt')
    with open(report_path, 'w') as f:
        f.write(report_text)
    print(f"\nSaved: {report_path}")

def main():
    if len(sys.argv) < 2 or '--help' in sys.argv:
        print("QUIC Performance Analysis Tool")
        print("\nUsage:")
        print("  python3 analyze_results.py <results_directory>")
        print("\nExamples:")
        print("  python3 analyze_results.py ../results/run_20251123_120000")
        print("  python3 analyze_results.py ../results  (uses latest run_* directory)")
        sys.exit(0)
    
    results_dir = sys.argv[1]
    
    # If results_dir is just ../results, find latest run_* directory
    if os.path.basename(results_dir) == 'results':
        run_dirs = glob.glob(os.path.join(results_dir, 'run_*'))
        if run_dirs:
            results_dir = max(run_dirs, key=os.path.getmtime)
            print(f"Using latest run directory: {results_dir}")
        else:
            print("No run_* directories found in results/")
            sys.exit(1)
    
    if not os.path.exists(results_dir):
        print(f"Error: Directory not found: {results_dir}")
        sys.exit(1)
    
    print(f"Loading test results from {results_dir}...")
    results = load_all_results(results_dir)
    
    if not results:
        return
        
    print(f"Analyzing {len(results)} test results...\n")
    
    # Create comparison table
    df = create_comparison_table(results)
    
    # Generate visualizations
    print("Generating charts...")
    plot_throughput_comparison(df, results_dir)
    plot_packet_metrics(df, results_dir)
    
    # Generate report
    generate_report(df, results_dir)
    
    # Save CSV
    csv_path = os.path.join(results_dir, 'performance_comparison.csv')
    df.to_csv(csv_path, index=False)
    print(f"Saved: {csv_path}")
    
    print("\n" + "="*80)
    print("Analysis complete!")
    print("="*80)
    print(f"\nAll output files saved in: {results_dir}")

if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"Error: {e}")
        import traceback
        traceback.print_exc()
