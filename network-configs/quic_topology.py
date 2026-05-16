#!/usr/bin/env python3
from mininet.net import Mininet
from mininet.node import Controller
from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import setLogLevel, info

def quicTopology():
    
    # Create network (no controller needed for simple L2 switching)
    net = Mininet(
        link=TCLink,
        autoSetMacs=True,
        autoStaticArp=True
    )
    
    # No controller needed for basic L2 switching
    
    info('*** Adding hosts\n')
    client = net.addHost('client', ip='10.0.0.1/24')
    server = net.addHost('server', ip='10.0.0.2/24')
    
    info('*** Adding switch\n')
    s1 = net.addSwitch('s1')
    
    info('*** Creating links\n')
    # Default: 100 Mbps, 10ms delay, no loss
    net.addLink(
        client, s1,
        cls=TCLink,
        bw=100,      # Bandwidth in Mbps
        delay='10ms', # Latency
        loss=0       # Packet loss percentage
    )
    
    net.addLink(
        server, s1,
        cls=TCLink,
        bw=100,
        delay='10ms',
        loss=0
    )
    
    info('*** Starting network\n')
    net.start()
    
    info('\n*** Network Configuration:\n')
    info(f'Client IP: {client.IP()}\n')
    info(f'Server IP: {server.IP()}\n')
    info('Bandwidth: 100 Mbps\n')
    info('Latency: 10ms (each direction)\n')
    info('Packet Loss: 0%\n')
    
    info('\n*** Testing connectivity\n')
    net.pingAll()
    
    info('\n*** QUIC Server/Client Commands:\n')
    info('On server host:\n')
    info('  server cd ~/quiche && ./target/release/examples/server\n')
    info('\nOn client host:\n')
    info('  client cd ~/quiche && ./target/release/examples/client https://10.0.0.2:4433\n')
    
    info('\n*** Network Modification Commands:\n')
    info('Change bandwidth:\n')
    info('  sh tc qdisc change dev s1-eth1 root tbf rate 10mbit burst 32kbit latency 400ms\n')
    info('\nAdd packet loss (5%):\n')
    info('  sh tc qdisc add dev s1-eth1 root netem loss 5%\n')
    info('\nAdd delay (50ms):\n')
    info('  sh tc qdisc add dev s1-eth1 root netem delay 50ms\n')
    
    info('\n*** Entering CLI (type "help" for commands)\n')
    CLI(net)
    
    info('*** Stopping network\n')
    net.stop()

def quicTopologyWithConditions(bw=100, delay='10ms', loss=0):
    """
    Create topology with custom network conditions
    
    Args:
        bw: Bandwidth in Mbps
        delay: Delay as string (e.g., '10ms', '50ms')
        loss: Packet loss percentage (0-100)
    """
    
    net = Mininet(
        controller=Controller,
        link=TCLink,
        autoSetMacs=True
    )
    
    info('*** Adding controller\n')
    net.addController('c0')
    
    info('*** Adding hosts\n')
    client = net.addHost('client', ip='10.0.0.1/24')
    server = net.addHost('server', ip='10.0.0.2/24')
    
    info('*** Adding switch\n')
    s1 = net.addSwitch('s1')
    
    info(f'*** Creating links (BW={bw}Mbps, Delay={delay}, Loss={loss}%)\n')
    net.addLink(
        client, s1,
        cls=TCLink,
        bw=bw,
        delay=delay,
        loss=loss
    )
    
    net.addLink(
        server, s1,
        cls=TCLink,
        bw=bw,
        delay=delay,
        loss=loss
    )
    
    info('*** Starting network\n')
    net.start()
    
    info('\n*** Network ready!\n')
    CLI(net)
    
    net.stop()

if __name__ == '__main__':
    setLogLevel('info')
    
    import sys
    
    if len(sys.argv) > 1:
        if sys.argv[1] == '--help':
            print("Usage:")
            print("  sudo python3 quic_topology.py                    # Default settings")
            print("  sudo python3 quic_topology.py --bw 10            # 10 Mbps")
            print("  sudo python3 quic_topology.py --delay 50ms       # 50ms delay")
            print("  sudo python3 quic_topology.py --loss 5           # 5% packet loss")
            print("  sudo python3 quic_topology.py --bw 50 --delay 20ms --loss 2")
            sys.exit(0)
        
        # Parse arguments
        bw = 100
        delay = '10ms'
        loss = 0
        
        i = 1
        while i < len(sys.argv):
            if sys.argv[i] == '--bw' and i+1 < len(sys.argv):
                bw = int(sys.argv[i+1])
                i += 2
            elif sys.argv[i] == '--delay' and i+1 < len(sys.argv):
                delay = sys.argv[i+1]
                i += 2
            elif sys.argv[i] == '--loss' and i+1 < len(sys.argv):
                loss = int(sys.argv[i+1])
                i += 2
            else:
                i += 1
        
        quicTopologyWithConditions(bw, delay, loss)
    else:
        quicTopology()
