#!/usr/bin/env python3

import json
import glob
import sys
import os
from pathlib import Path

class OptimizationEngine:
    def __init__(self, results_dir, rtt_results_dir=None):
        self.results_dir = results_dir
        self.rtt_results_dir = rtt_results_dir
        self.results = []
        self.rtt_results = []
        self.baseline = None
        self.baseline_rtt = None
        
    def load_results(self):
        """Load all test results"""
        # Load performance test results
        json_files = glob.glob(os.path.join(self.results_dir, "quic_results_*.json"))
        
        for f in json_files:
            with open(f, 'r') as file:
                data = json.load(file)
                self.results.append(data)
                
                if data['test_name'] == 'baseline':
                    self.baseline = data
        
        print(f"Loaded {len(self.results)} performance test results")
        
        # Load RTT results if directory provided
        if self.rtt_results_dir and os.path.exists(self.rtt_results_dir):
            rtt_files = glob.glob(os.path.join(self.rtt_results_dir, "rtt_results_*.json"))
            
            for f in rtt_files:
                with open(f, 'r') as file:
                    data = json.load(file)
                    self.rtt_results.append(data)
                    
                    if data['test_name'] == 'baseline':
                        self.baseline_rtt = data
            
            print(f"Loaded {len(self.rtt_results)} RTT test results")
        
        return len(self.results) > 0
    
    def analyze_latency_impact(self):
        """Analyze high latency scenario"""
        high_latency = next((r for r in self.results if r['test_name'] == 'high_latency'), None)
        
        if not high_latency or not self.baseline:
            return []
        
        baseline_throughput = self.baseline['send'].get('throughput_mbps', 0)
        latency_throughput = high_latency['send'].get('throughput_mbps', 0)
        
        degradation = ((baseline_throughput - latency_throughput) / baseline_throughput) * 100
        
        recommendations = []
        
        if degradation > 40:
            recommendations.append({
                'priority': 'HIGH',
                'category': 'Latency Optimization',
                'issue': f'High latency causes {degradation:.1f}% throughput degradation',
                'recommendations': [
                    'Increase initial congestion window (INIT_CWND) from default 10 to 20-32 packets',
                    'Enable BBR congestion control algorithm (better for high-latency networks)',
                    'Tune QUIC max_ack_delay parameter to reduce acknowledgment delays',
                    'Consider increasing max_udp_payload_size to 1350-1450 bytes'
                ],
                'expected_improvement': '20-30% throughput improvement in high-latency scenarios'
            })
        
        return recommendations
    
    def analyze_packet_patterns(self):
        """Analyze send/recv patterns"""
        if not self.baseline:
            return []
        
        recommendations = []
        
        send_count = self.baseline['send'].get('packet_count', 0)
        recv_count = self.baseline['recv'].get('packet_count', 0)
        ratio = self.baseline['overall'].get('send_recv_ratio', 0)
        
        # Analyze send/recv ratio
        if ratio > 0.8:
            recommendations.append({
                'priority': 'LOW',
                'category': 'ACK Optimization',
                'issue': f'High send/recv ratio ({ratio:.2f}) indicates excessive acknowledgments',
                'recommendations': [
                    'Enable ACK decimation to reduce ACK frequency',
                    'Increase max_ack_delay to batch acknowledgments',
                    'Consider delayed ACK strategies'
                ],
                'expected_improvement': 'Reduced overhead, 5-10% throughput gain'
            })
        elif ratio < 0.4:
            recommendations.append({
                'priority': 'LOW',
                'category': 'Send Rate',
                'issue': f'Low send/recv ratio ({ratio:.2f}) may indicate conservative sending',
                'recommendations': [
                    'Check if sender is application-limited',
                    'Increase send buffer size',
                    'Verify congestion window is not artificially limited'
                ],
                'expected_improvement': 'Better utilization of available bandwidth'
            })
        
        return recommendations

    def analyze_packet_loss_impact(self):
        """Analyze packet loss scenario"""
        packet_loss = next((r for r in self.results if r['test_name'] == 'packet_loss'), None)
        
        if not packet_loss or not self.baseline:
            return []
        
        baseline_throughput = self.baseline['send'].get('throughput_mbps', 0)
        loss_throughput = packet_loss['send'].get('throughput_mbps', 0)
        
        degradation = ((baseline_throughput - loss_throughput) / baseline_throughput) * 100
        
        recommendations = []
        
        if degradation > 30:
            recommendations.append({
                'priority': 'HIGH',
                'category': 'Loss Recovery',
                'issue': f'5% packet loss causes {degradation:.1f}% throughput degradation',
                'recommendations': [
                    'Enable Forward Error Correction (FEC) if available in your QUIC implementation',
                    'Tune loss detection threshold (kTimeThreshold) to be more aggressive',
                    'Implement Packet Pacing to avoid burst losses',
                    'Consider Proportional Rate Reduction (PRR) for congestion control',
                    'Enable early retransmit mechanism'
                ],
                'expected_improvement': '15-25% throughput recovery under packet loss'
            })
        
        return recommendations
    
    def analyze_bandwidth_utilization(self):
        """Analyze bandwidth utilization"""
        low_bw = next((r for r in self.results if r['test_name'] == 'low_bandwidth'), None)
        
        if not low_bw or not self.baseline:
            return []
        
        recommendations = []
        
        baseline_throughput = self.baseline['send'].get('throughput_mbps', 0)
        
        # If throughput is very low, suggest improvements
        if baseline_throughput < 0.1:
            recommendations.append({
                'priority': 'MEDIUM',
                'category': 'Bandwidth Utilization',
                'issue': f'Current throughput ({baseline_throughput:.3f} Mbps) is very low',
                'recommendations': [
                    'Increase sending rate by tuning pacing_rate parameter',
                    'Enable GSO (Generic Segmentation Offload) for batch sending',
                    'Optimize packet size based on Path MTU Discovery',
                    'Reduce application-layer overhead (smaller headers, compression)'
                ],
                'expected_improvement': '2-3x throughput improvement with proper tuning'
            })
        
        return recommendations
    
    def analyze_rtt_data(self):
        """Analyze RTT measurements"""
        if not self.rtt_results:
            return []
        
        recommendations = []
        
        # Find high latency test
        high_latency_rtt = next((r for r in self.rtt_results if r['test_name'] == 'high_latency'), None)
        packet_loss_rtt = next((r for r in self.rtt_results if r['test_name'] == 'packet_loss'), None)
        
        if high_latency_rtt and 'rtt' in high_latency_rtt and high_latency_rtt['rtt']:
            avg_rtt = high_latency_rtt['rtt']['avg_ms']
            max_rtt = high_latency_rtt['rtt']['max_ms']
            
            if avg_rtt > 40:  # High RTT detected
                recommendations.append({
                    'priority': 'HIGH',
                    'category': 'RTT Optimization',
                    'issue': f'Measured RTT is {avg_rtt:.2f}ms (max: {max_rtt:.2f}ms) under high latency',
                    'recommendations': [
                        'Enable TCP Fast Open equivalent for QUIC (0-RTT resumption)',
                        'Optimize TLS certificate chain to reduce handshake overhead',
                        'Implement connection pre-warming for predictable connections',
                        'Use BBR congestion control which performs better in high-RTT scenarios',
                        'Consider increasing initial_max_data to reduce round trips'
                    ],
                    'expected_improvement': 'Reduce effective latency by 20-40% through fewer round trips'
                })
        
        # Analyze RTT variance
        if packet_loss_rtt and 'rtt' in packet_loss_rtt and packet_loss_rtt['rtt']:
            min_rtt = packet_loss_rtt['rtt']['min_ms']
            max_rtt = packet_loss_rtt['rtt']['max_ms']
            variance = max_rtt - min_rtt
            
            if variance > 5:  # High variance
                recommendations.append({
                    'priority': 'MEDIUM',
                    'category': 'RTT Stability',
                    'issue': f'RTT variance is high ({variance:.2f}ms range: {min_rtt:.2f}-{max_rtt:.2f}ms)',
                    'recommendations': [
                        'Implement adaptive pacing to smooth out packet transmission',
                        'Enable jitter buffer if not already active',
                        'Consider using pacing_gain parameter in congestion control',
                        'Monitor for network path changes and adapt accordingly'
                    ],
                    'expected_improvement': 'More stable performance, fewer spurious timeouts'
                })
        
        return recommendations
        """Analyze send/recv patterns"""
        if not self.baseline:
            return []
        
        recommendations = []
        
        send_count = self.baseline['send'].get('packet_count', 0)
        recv_count = self.baseline['recv'].get('packet_count', 0)
        ratio = self.baseline['overall'].get('send_recv_ratio', 0)
        
        # Analyze send/recv ratio
        if ratio > 0.8:
            recommendations.append({
                'priority': 'LOW',
                'category': 'ACK Optimization',
                'issue': f'High send/recv ratio ({ratio:.2f}) indicates excessive acknowledgments',
                'recommendations': [
                    'Enable ACK decimation to reduce ACK frequency',
                    'Increase max_ack_delay to batch acknowledgments',
                    'Consider delayed ACK strategies'
                ],
                'expected_improvement': 'Reduced overhead, 5-10% throughput gain'
            })
        elif ratio < 0.4:
            recommendations.append({
                'priority': 'LOW',
                'category': 'Send Rate',
                'issue': f'Low send/recv ratio ({ratio:.2f}) may indicate conservative sending',
                'recommendations': [
                    'Check if sender is application-limited',
                    'Increase send buffer size',
                    'Verify congestion window is not artificially limited'
                ],
                'expected_improvement': 'Better utilization of available bandwidth'
            })
        
        return recommendations
    
    def generate_ebpf_recommendations(self):
        """eBPF-specific optimizations"""
        return [{
            'priority': 'MEDIUM',
            'category': 'eBPF Monitoring Enhancements',
            'issue': 'Current monitoring can be enhanced for better insights',
            'recommendations': [
                'Add per-connection RTT tracking with connection ID',
                'Track retransmission events explicitly',
                'Monitor congestion window evolution over time',
                'Add handshake latency breakdown (ClientHello → ServerHello → etc)',
                'Implement stream-level performance tracking'
            ],
            'expected_improvement': 'Better visibility into performance bottlenecks'
        }]
    
    def generate_general_recommendations(self):
        """General QUIC optimization recommendations"""
        return [
            {
                'priority': 'MEDIUM',
                'category': 'Connection Parameters',
                'issue': 'Default QUIC parameters may not be optimal',
                'recommendations': [
                    'max_idle_timeout: Increase from 30s to 60s for long-lived connections',
                    'max_udp_payload_size: Tune based on network MTU (1200-1450 bytes)',
                    'initial_max_data: Increase flow control window for high-BDP networks',
                    'initial_max_stream_data_bidi_remote: Tune per-stream limits'
                ],
                'expected_improvement': 'Better resource utilization and connection stability'
            },
            {
                'priority': 'LOW',
                'category': 'Implementation Best Practices',
                'issue': 'Application-level optimizations',
                'recommendations': [
                    'Use connection migration for mobile clients',
                    'Enable 0-RTT for returning clients',
                    'Implement proper connection pooling',
                    'Use stream multiplexing effectively',
                    'Optimize TLS certificate chain'
                ],
                'expected_improvement': 'Reduced connection overhead and latency'
            }
        ]
    
    def prioritize_recommendations(self, all_recs):
        """Sort recommendations by priority"""
        priority_order = {'HIGH': 0, 'MEDIUM': 1, 'LOW': 2}
        return sorted(all_recs, key=lambda x: priority_order.get(x['priority'], 3))
    
    def generate_report(self):
        """Generate complete optimization report"""
        all_recommendations = []
        
        # Collect all recommendations
        all_recommendations.extend(self.analyze_latency_impact())
        all_recommendations.extend(self.analyze_packet_loss_impact())
        all_recommendations.extend(self.analyze_bandwidth_utilization())
        all_recommendations.extend(self.analyze_rtt_data())
        all_recommendations.extend(self.analyze_packet_patterns())
        all_recommendations.extend(self.generate_ebpf_recommendations())
        all_recommendations.extend(self.generate_general_recommendations())
        
        # Prioritize
        all_recommendations = self.prioritize_recommendations(all_recommendations)
        
        return all_recommendations
    
    def print_report(self, recommendations):
        """Print formatted report"""
        print("\n" + "="*80)
        print("QUIC PERFORMANCE OPTIMIZATION RECOMMENDATIONS")
        print("="*80)
        print(f"\nBased on {len(self.results)} performance tests", end="")
        if self.rtt_results:
            print(f" and {len(self.rtt_results)} RTT tests")
        else:
            print()
        
        if self.baseline:
            print(f"\nBaseline Performance:")
            print(f"  Throughput: {self.baseline['send'].get('throughput_mbps', 0):.3f} Mbps")
            print(f"  Packets: {self.baseline['overall']['total_packets']}")
        
        if self.baseline_rtt and 'rtt' in self.baseline_rtt and self.baseline_rtt['rtt']:
            print(f"\nBaseline RTT:")
            print(f"  Average: {self.baseline_rtt['rtt']['avg_ms']:.2f} ms")
            print(f"  Median: {self.baseline_rtt['rtt']['median_ms']:.2f} ms")
        
        print("\n" + "-"*80)
        
        for i, rec in enumerate(recommendations, 1):
            priority_symbol = {
                'HIGH': 'high',
                'MEDIUM': 'medium',
                'LOW': 'low'
            }.get(rec['priority'], 'no change')
            
            print(f"\n{priority_symbol} RECOMMENDATION #{i} [{rec['priority']} PRIORITY]")
            print(f"Category: {rec['category']}")
            print(f"\nIssue:")
            print(f"  {rec['issue']}")
            print(f"\nRecommendations:")
            for j, r in enumerate(rec['recommendations'], 1):
                print(f"  {j}. {r}")
            print(f"\nExpected Impact:")
            print(f"  {rec['expected_improvement']}")
            print("-"*80)
        
        print("\n" + "="*80)
        print("IMPLEMENTATION PRIORITY")
        print("="*80)
        
        high_priority = [r for r in recommendations if r['priority'] == 'HIGH']
        medium_priority = [r for r in recommendations if r['priority'] == 'MEDIUM']
        
        if high_priority:
            print("\nIMPLEMENT IMMEDIATELY:")
            for rec in high_priority:
                print(f"  • {rec['category']}: {rec['issue']}")
        
        if medium_priority:
            print("\nIMPLEMENT NEXT:")
            for rec in medium_priority:
                print(f"  • {rec['category']}")
        
        print("\n" + "="*80)
    
    def save_report(self, recommendations):
        """Save report to file"""
        # JSON format
        json_file = os.path.join(self.results_dir, "optimization_recommendations.json")
        with open(json_file, 'w') as f:
            json.dump(recommendations, f, indent=2)
        print(f"\nJSON report saved: {json_file}")
        
        # Text format
        txt_file = os.path.join(self.results_dir, "optimization_recommendations.txt")
        with open(txt_file, 'w') as f:
            f.write("="*80 + "\n")
            f.write("QUIC PERFORMANCE OPTIMIZATION RECOMMENDATIONS\n")
            f.write("="*80 + "\n\n")
            
            for i, rec in enumerate(recommendations, 1):
                f.write(f"\nRECOMMENDATION #{i} [{rec['priority']} PRIORITY]\n")
                f.write(f"Category: {rec['category']}\n")
                f.write(f"\nIssue: {rec['issue']}\n")
                f.write(f"\nRecommendations:\n")
                for j, r in enumerate(rec['recommendations'], 1):
                    f.write(f"  {j}. {r}\n")
                f.write(f"\nExpected Impact: {rec['expected_improvement']}\n")
                f.write("-"*80 + "\n")
        
        print(f"text report saved: {txt_file}")

def main():
    if len(sys.argv) < 2 or '--help' in sys.argv:
        print("QUIC Optimization Recommendation Generator")
        print("\nUsage:")
        print("  python3 generate_recommendations.py <results_dir> [rtt_results_dir]")
        print("\nExamples:")
        print("  python3 generate_recommendations.py ../results/run_20251123_134008")
        print("  python3 generate_recommendations.py ../results/run_20251123_134008 ../results/rtt_run_20251123_140659")
        sys.exit(0)
    
    results_dir = sys.argv[1]
    rtt_results_dir = sys.argv[2] if len(sys.argv) > 2 else None
    
    if not os.path.exists(results_dir):
        print(f"Error: Directory not found: {results_dir}")
        sys.exit(1)
    
    if rtt_results_dir and not os.path.exists(rtt_results_dir):
        print(f"Warning: RTT directory not found: {rtt_results_dir}")
        rtt_results_dir = None
    
    engine = OptimizationEngine(results_dir, rtt_results_dir)
    
    if not engine.load_results():
        print("No test results found!")
        sys.exit(1)
    
    print("\nGenerating optimization recommendations...")
    recommendations = engine.generate_report()
    
    engine.print_report(recommendations)
    engine.save_report(recommendations)
    
    print("\npptimization recommendations generated successfully!")

if __name__ == "__main__":
    main()
