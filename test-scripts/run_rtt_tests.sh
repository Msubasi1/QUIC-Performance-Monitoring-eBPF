#!/bin/bash

QUIC_DIR="$PWD"
PROJECT_DIR="$QUIC_DIR"
TEST_DURATION=30

# Create timestamped run directory
RUN_DIR="$PROJECT_DIR/results/rtt_run_$(date +%Y%m%d_%H%M%S)"
mkdir -p "$RUN_DIR"

echo ""
echo "Results will be saved to: $RUN_DIR"
echo ""

# Test scenarios
declare -a TESTS=(
    "baseline:0:0:100"
    "low_bandwidth:0:0:10"
    "high_latency:50:0:100"
    "packet_loss:0:5:100"
    "combined_stress:50:2:10"
)

echo "Will run ${#TESTS[@]} RTT analysis scenarios"
echo "Each test duration: ${TEST_DURATION}  seconds"
echo ""

# Function to run QUIC client repeatedly
run_clients() {
    local duration=$1
    local count=$((duration / 1))
    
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
    echo "RTT Test: $test_name"
    echo "  Delay: ${delay}ms"
    echo "  Loss: ${loss}%"
    echo "  Bandwidth: ${bandwidth}Mbps"
    echo "=========================================="
    
    # Configure network conditions
    if [ "$test_name" != "baseline" ]; then
        echo "Configuring network conditions..."
        
        sudo tc qdisc del dev lo root 2>/dev/null
        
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
    echo "Starting RTT measurement..."
    
    # Start server
    $QUIC_DIR/target/release/examples/server > /dev/null 2>&1 &
    SERVER_PID=$!
    sleep 2
    
    # Start RTT monitor
    sudo python3 "$PROJECT_DIR/ebpf-probes/quic_rtt_monitor.py" "$test_name" "$TEST_DURATION" "$RUN_DIR" > /tmp/rtt_${test_name}.log 2>&1 &
    RTT_PID=$!
    sleep 2
    
    # Run clients
    echo "Running QUIC clients for ${TEST_DURATION} seconds"
    run_clients $TEST_DURATION
    
    # Wait for RTT monitor
    wait $RTT_PID
    
    # Stop server
    kill $SERVER_PID 2>/dev/null
    wait $SERVER_PID 2>/dev/null
    
    # Clear network conditions
    sudo tc qdisc del dev lo root 2>/dev/null
    
    echo " rtt test finished $test_name"
    echo ""
    
    sleep 3
done

# Create summary
cat > "$RUN_DIR/TEST_SUMMARY.txt" << EOF
RTT Analysis Run: $(basename $RUN_DIR)
Date: $(date)
Location: $RUN_DIR

Test Scenarios:
1. baseline - Normal network conditions
2. low_bandwidth - 10 Mbps bandwidth limit
3. high_latency - 50ms added latency
4. packet_loss - 5% packet loss
5. combined_stress - Multiple conditions combined

Files per test:
- rtt_results_<test>_*.json - RTT statistics
- rtt_samples_<test>.csv - Individual RTT measurements
- packet_timeline_<test>.csv - Packet send/recv timeline

To analyze RTT results:
  cd $PROJECT_DIR/analysis
  python3 analyze_rtt_results.py $RUN_DIR
EOF

echo ""
echo "Results saved in: $RUN_DIR"
echo ""
echo "Files:"
ls -lh "$RUN_DIR" | head -20
echo ""
echo "To analyzerttt results, run:"
echo "  sudo analysis/analyze_rtt_results.py $RUN_DIR"
