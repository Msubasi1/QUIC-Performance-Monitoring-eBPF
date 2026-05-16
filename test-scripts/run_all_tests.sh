#!/bin/bash
QUIC_DIR="$PWD"
PROJECT_DIR="$QUIC_DIR"
TEST_DURATION=30

# Create timestamped run directory
RUN_DIR="$PROJECT_DIR/results/run_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RUN_DIR"

echo ""
echo "Results will be saved to: $RUN_DIR"
echo ""

# Test scenarios
declare -a TESTS=(
    "baseline:0:0:100"           # name:delay_ms:loss_%:bandwidth_mbps
    "low_bandwidth:0:0:10"
    "high_latency:50:0:100"
    "packet_loss:0:5:100"
    "combined_stress:50:2:10"
)

echo "Will run ${#TESTS[@]} test scenarios"
echo "Each test duration: ${TEST_DURATION} seconds"
echo ""

# Function to run QUIC client repeatedly
run_clients() {
    local duration=$1
    local count=$((duration / 1))  # 1 request per second
    
    echo "Sending $count requests over $duration seconds..."
    for i in $(seq 1 $count); do
        $QUIC_DIR/target/release/examples/client https://127.0.0.1:4433 > /dev/null 2>&1
        echo -n "."
        sleep 1
    done
    echo ""
}

# Run each test
for test_config in "${TESTS[@]}"; do
    IFS=':' read -r test_name delay loss bandwidth <<< "$test_config"
    
    echo "=========================================="
    echo "Test: $test_name"
    echo "  Delay: ${delay}ms"
    echo "  Loss: ${loss}%"
    echo "  Bandwidth: ${bandwidth}Mbps"
    echo "=========================================="
    
    # Configure tc (traffic control) if not baseline
    if [ "$test_name" != "baseline" ]; then
        echo "Configuring network conditions..."
        
        # Clear existing rules
        sudo tc qdisc del dev lo root 2>/dev/null
        
        # Apply new conditions
        if [ "$delay" != "0" ] || [ "$loss" != "0" ]; then
            cmd="sudo tc qdisc add dev lo root netem"
            [ "$delay" != "0" ] && cmd="$cmd delay ${delay}ms"
            [ "$loss" != "0" ] && cmd="$cmd loss ${loss}%"
            eval $cmd
        fi
        
        if [ "$bandwidth" != "100" ]; then
            sudo tc qdisc add dev lo root netem rate ${bandwidth}mbit
        fi
        
        sleep 2
    fi
    
    echo ""
    echo "Starting data collection..."
    
    # Start server in background
    $QUIC_DIR/target/release/examples/server > /dev/null 2>&1 &
    SERVER_PID=$!
    sleep 2
    
    # Start data collector with output to run directory
    sudo python3 "$PROJECT_DIR/ebpf-probes/quic_data_collector.py" "$test_name" "$TEST_DURATION" "$RUN_DIR" > /tmp/collector_${test_name}.log 2>&1 &
    COLLECTOR_PID=$!
    sleep 2
    
    # Run clients
    echo "Running QUIC clients for ${TEST_DURATION} seconds"
    run_clients $TEST_DURATION
    
    # Wait for collector to finish
    wait $COLLECTOR_PID
    
    # Stop server
    kill $SERVER_PID 2>/dev/null
    wait $SERVER_PID 2>/dev/null
    
    # Clear network conditions
    sudo tc qdisc del dev lo root 2>/dev/null
    
    echo "test finished $test_name"
    echo ""
    
    # Brief pause between tests
    sleep 3
done

# Create run summary
cat > "$RUN_DIR/TEST_SUMMARY.txt" << EOF
Test Run: $(basename $RUN_DIR)
Date: $(date)
Location: $RUN_DIR

Test Scenarios:
1. baseline - Normal network conditions
2. low_bandwidth - 10 Mbps bandwidth limit
3. high_latency - 50ms added latency
4. packet_loss - 5% packet loss
5. combined_stress - Multiple conditions combined

Files:
- quic_results_*.json - Raw test data (JSON)
- quic_results_*.csv - Raw test data (CSV)
- After analysis:
  - throughput_comparison.png
  - packet_metrics.png
  - performance_report.txt
  - performance_comparison.csv

To analyze results:
  cd $PROJECT_DIR/analysis
  sudo python3 analyze_results.py $RUN_DIR
EOF

echo ""
echo "Results saved in: $RUN_DIR"
echo ""
echo "Files:"
ls -lh "$RUN_DIR"
echo ""
echo "To analyze results, run:"
echo "  sudo analysis/analyze_results.py $RUN_DIR"
