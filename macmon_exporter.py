#!/usr/bin/env python3
"""
Macmon Prometheus Exporter
Converts macmon JSON output to Prometheus metrics format for Mac M4 monitoring
"""

import subprocess
import json
import time
import os
from http.server import HTTPServer, BaseHTTPRequestHandler
import threading
import logging
from datetime import datetime

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class MacmonCollector:
    def __init__(self):
        self.latest_metrics = {}
        self.collecting = True
        self.last_update = None
        
    def collect_metrics(self):
        """Continuously collect macmon metrics"""
        logger.info("Starting macmon metrics collection...")
        
        while self.collecting:
            try:
                # Run macmon pipe with one sample
                result = subprocess.run([
                    'macmon', 'pipe', '-s', '1', '--soc-info'
                ], capture_output=True, text=True, timeout=30)
                
                if result.returncode == 0:
                    # Parse JSON output
                    data = json.loads(result.stdout.strip())
                    self.latest_metrics = data
                    self.last_update = datetime.now()
                    logger.debug(f"Updated metrics: {len(data)} keys")
                else:
                    logger.error(f"macmon failed with return code {result.returncode}: {result.stderr}")
                    
            except subprocess.TimeoutExpired:
                logger.error("macmon command timed out")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse macmon JSON output: {e}")
            except Exception as e:
                logger.error(f"Error collecting metrics: {e}")
                
            time.sleep(15)  # Sample every 15 seconds
    
    def get_prometheus_metrics(self):
        """Convert macmon data to Prometheus format"""
        if not self.latest_metrics:
            return "# No metrics available\n"
            
        output = []
        data = self.latest_metrics
        
        # CPU Metrics
        output.append("# HELP mac_cpu_power_watts Mac CPU power consumption in watts")
        output.append("# TYPE mac_cpu_power_watts gauge")
        output.append(f"mac_cpu_power_watts {data.get('cpu_power', 0)}")
        
        # Performance CPU (P-cores) usage
        if 'pcpu_usage' in data and len(data['pcpu_usage']) >= 2:
            output.append("# HELP mac_pcpu_usage_percent Mac Performance CPU cores usage percentage")
            output.append("# TYPE mac_pcpu_usage_percent gauge")
            output.append(f"mac_pcpu_usage_percent {data['pcpu_usage'][1] * 100}")
            
            output.append("# HELP mac_pcpu_frequency_mhz Mac Performance CPU cores frequency in MHz")
            output.append("# TYPE mac_pcpu_frequency_mhz gauge")
            output.append(f"mac_pcpu_frequency_mhz {data['pcpu_usage'][0]}")
        
        # Efficiency CPU (E-cores) usage
        if 'ecpu_usage' in data and len(data['ecpu_usage']) >= 2:
            output.append("# HELP mac_ecpu_usage_percent Mac Efficiency CPU cores usage percentage")
            output.append("# TYPE mac_ecpu_usage_percent gauge")
            output.append(f"mac_ecpu_usage_percent {data['ecpu_usage'][1] * 100}")
            
            output.append("# HELP mac_ecpu_frequency_mhz Mac Efficiency CPU cores frequency in MHz")
            output.append("# TYPE mac_ecpu_frequency_mhz gauge")
            output.append(f"mac_ecpu_frequency_mhz {data['ecpu_usage'][0]}")
        
        # Combined CPU usage (for dashboard compatibility)
        pcpu_usage = data.get('pcpu_usage', [0, 0])[1] if len(data.get('pcpu_usage', [])) >= 2 else 0
        ecpu_usage = data.get('ecpu_usage', [0, 0])[1] if len(data.get('ecpu_usage', [])) >= 2 else 0
        combined_cpu = ((pcpu_usage * 8) + (ecpu_usage * 4)) / 12 * 100  # Weighted by core count
        
        output.append("# HELP mac_cpu_usage_percent Mac combined CPU usage percentage")
        output.append("# TYPE mac_cpu_usage_percent gauge")
        output.append(f"mac_cpu_usage_percent {combined_cpu}")
        
        # GPU Metrics
        output.append("# HELP mac_gpu_power_watts Mac GPU power consumption in watts")
        output.append("# TYPE mac_gpu_power_watts gauge")
        output.append(f"mac_gpu_power_watts {data.get('gpu_power', 0)}")
        
        if 'gpu_usage' in data and len(data['gpu_usage']) >= 2:
            output.append("# HELP mac_gpu_usage_percent Mac GPU usage percentage")
            output.append("# TYPE mac_gpu_usage_percent gauge")
            output.append(f"mac_gpu_usage_percent {data['gpu_usage'][1] * 100}")
            
            output.append("# HELP mac_gpu_frequency_mhz Mac GPU frequency in MHz")
            output.append("# TYPE mac_gpu_frequency_mhz gauge")
            output.append(f"mac_gpu_frequency_mhz {data['gpu_usage'][0]}")
        
        # Neural Engine (ANE) Metrics
        ane_power = data.get('ane_power', 0)
        ane_max_power = 8.0  # ANE max power estimate (same as asitop)
        ane_usage_percent = (ane_power / ane_max_power) * 100 if ane_max_power > 0 else 0
        
        output.append("# HELP mac_ane_power_watts Mac Apple Neural Engine power consumption in watts")
        output.append("# TYPE mac_ane_power_watts gauge")
        output.append(f"mac_ane_power_watts {ane_power}")
        
        output.append("# HELP mac_ane_usage_percent Mac Apple Neural Engine usage percentage")
        output.append("# TYPE mac_ane_usage_percent gauge")
        output.append(f"mac_ane_usage_percent {ane_usage_percent}")
        
        # Temperature Metrics
        if 'temp' in data:
            temp_data = data['temp']
            
            output.append("# HELP mac_cpu_temperature_celsius Mac CPU average temperature in celsius")
            output.append("# TYPE mac_cpu_temperature_celsius gauge")
            output.append(f"mac_cpu_temperature_celsius {temp_data.get('cpu_temp_avg', 0)}")
            
            output.append("# HELP mac_gpu_temperature_celsius Mac GPU average temperature in celsius")
            output.append("# TYPE mac_gpu_temperature_celsius gauge")
            output.append(f"mac_gpu_temperature_celsius {temp_data.get('gpu_temp_avg', 0)}")
        
        # Memory Metrics
        if 'memory' in data:
            mem_data = data['memory']
            ram_total = mem_data.get('ram_total', 1)
            ram_usage = mem_data.get('ram_usage', 0)
            ram_usage_percent = (ram_usage / ram_total) * 100 if ram_total > 0 else 0
            
            output.append("# HELP mac_memory_usage_percent Mac RAM usage percentage")
            output.append("# TYPE mac_memory_usage_percent gauge")
            output.append(f"mac_memory_usage_percent {ram_usage_percent}")
            
            output.append("# HELP mac_memory_usage_bytes Mac RAM usage in bytes")
            output.append("# TYPE mac_memory_usage_bytes gauge")
            output.append(f"mac_memory_usage_bytes {ram_usage}")
            
            output.append("# HELP mac_memory_total_bytes Mac total RAM in bytes")
            output.append("# TYPE mac_memory_total_bytes gauge")
            output.append(f"mac_memory_total_bytes {ram_total}")
        
        # Power Metrics
        output.append("# HELP mac_system_power_watts Mac total system power consumption in watts")
        output.append("# TYPE mac_system_power_watts gauge")
        output.append(f"mac_system_power_watts {data.get('sys_power', 0)}")
        
        output.append("# HELP mac_all_power_watts Mac all components power consumption in watts")
        output.append("# TYPE mac_all_power_watts gauge")
        output.append(f"mac_all_power_watts {data.get('all_power', 0)}")
        
        output.append("# HELP mac_ram_power_watts Mac RAM power consumption in watts")
        output.append("# TYPE mac_ram_power_watts gauge")
        output.append(f"mac_ram_power_watts {data.get('ram_power', 0)}")
        
        # Chip Info (static metrics)
        if 'soc' in data:
            soc_data = data['soc']
            
            output.append("# HELP mac_chip_info Mac chip information")
            output.append("# TYPE mac_chip_info gauge")
            chip_name = soc_data.get('chip_name', 'unknown').replace(' ', '_')
            mac_model = soc_data.get('mac_model', 'unknown')
            output.append(f'mac_chip_info{{chip_name="{chip_name}",mac_model="{mac_model}",memory_gb="{soc_data.get("memory_gb", 0)}"}} 1')
            
            output.append("# HELP mac_pcpu_cores Mac Performance CPU core count")
            output.append("# TYPE mac_pcpu_cores gauge")
            output.append(f"mac_pcpu_cores {soc_data.get('pcpu_cores', 0)}")
            
            output.append("# HELP mac_ecpu_cores Mac Efficiency CPU core count")
            output.append("# TYPE mac_ecpu_cores gauge")
            output.append(f"mac_ecpu_cores {soc_data.get('ecpu_cores', 0)}")
            
            output.append("# HELP mac_gpu_cores Mac GPU core count")
            output.append("# TYPE mac_gpu_cores gauge")
            output.append(f"mac_gpu_cores {soc_data.get('gpu_cores', 0)}")
        
        return '\n'.join(output) + '\n'

class PrometheusHandler(BaseHTTPRequestHandler):
    def __init__(self, collector, *args, **kwargs):
        self.collector = collector
        super().__init__(*args, **kwargs)
    
    def do_GET(self):
        if self.path == '/metrics':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain; charset=utf-8')
            self.end_headers()
            
            try:
                metrics = self.collector.get_prometheus_metrics()
                self.wfile.write(metrics.encode('utf-8'))
            except Exception as e:
                logger.error(f"Error generating metrics: {e}")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error: {e}".encode('utf-8'))
        elif self.path == '/health':
            self.send_response(200)
            self.send_header('Content-Type', 'text/plain')
            self.end_headers()
            status = "OK" if self.collector.last_update else "No data"
            self.wfile.write(status.encode('utf-8'))
        else:
            self.send_response(404)
            self.end_headers()
    
    def log_message(self, format, *args):
        # Reduce noise - only log errors
        if "GET /metrics" not in format % args:
            logger.info(format % args)

def create_handler(collector):
    def handler(*args, **kwargs):
        return PrometheusHandler(collector, *args, **kwargs)
    return handler

if __name__ == "__main__":
    collector = MacmonCollector()
    
    # Start metrics collection in background thread
    metrics_thread = threading.Thread(target=collector.collect_metrics, daemon=True)
    metrics_thread.start()
    
    # Start HTTP server
    port = int(os.environ.get('MACMON_EXPORTER_PORT', 9101))
    handler = create_handler(collector)
    httpd = HTTPServer(('0.0.0.0', port), handler)
    
    logger.info(f"Macmon Prometheus Exporter started on port {port}")
    logger.info(f"Metrics available at http://localhost:{port}/metrics")
    logger.info(f"Health check available at http://localhost:{port}/health")
    
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        collector.collecting = False
        httpd.shutdown()
        logger.info("Exporter stopped")