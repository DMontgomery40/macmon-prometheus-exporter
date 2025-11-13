#!/usr/bin/env python3
"""
Macmon Exporter
- Prometheus metrics at /metrics
- Raw JSON at /json (for tools like cosmotop)
- Health check at /health

Supports two input modes:
- macmon: invokes the macmon CLI directly
- file:   reads periodic JSON written to a file (for Docker on macOS)
"""

import argparse
import json
import logging
import os
import subprocess
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import Optional

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


class MacmonCollector:
    def __init__(
        self,
        *,
        mode: str = "macmon",
        json_file: Optional[str] = None,
        sample_interval: int = 15,
        macmon_cmd: str = "macmon",
        enrich_iostat: bool = True,
    ):
        self.latest_metrics = {}
        self.collecting = True
        self.last_update = None
        self.mode = mode
        self.json_file = json_file
        self.sample_interval = max(1, int(sample_interval))
        self.macmon_cmd = macmon_cmd
        self.enrich_iostat = enrich_iostat

    def collect_metrics(self):
        if self.mode == "file":
            logger.info(
                f"Starting file-based metrics collection from {self.json_file} (every {self.sample_interval}s)..."
            )
            self._collect_from_file_loop()
        else:
            logger.info("Starting macmon metrics collection via macmon CLI...")
            # One-time diagnostics
            try:
                ver = subprocess.run(
                    [self.macmon_cmd, "--version"], capture_output=True, text=True, timeout=10
                )
                logger.info(
                    f"macmon --version rc={ver.returncode} out='{ver.stdout.strip()}' err='{ver.stderr.strip()}'"
                )
            except Exception as e:
                logger.warning(f"macmon version check failed: {e}")
            self._collect_from_macmon_loop()

    def _collect_from_macmon_loop(self):
        while self.collecting:
            try:
                result = subprocess.run(
                    [self.macmon_cmd, "pipe", "-s", "1", "--soc-info"],
                    capture_output=True,
                    text=True,
                    timeout=30,
                )
                if result.returncode == 0:
                    data = json.loads(result.stdout.strip())
                    if self.enrich_iostat:
                        try:
                            mb_s = self._read_iostat_total_mb_s()
                            if mb_s is not None:
                                data["disk_io_mb_s"] = mb_s
                        except Exception as e:
                            logger.debug(f"iostat enrichment failed: {e}")
                    self.latest_metrics = data
                    self.last_update = datetime.now()
                else:
                    logger.error(
                        f"macmon failed with return code {result.returncode}: {result.stderr}"
                    )
            except subprocess.TimeoutExpired:
                logger.error("macmon command timed out")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse macmon JSON output: {e}")
            except FileNotFoundError:
                logger.error(f"macmon command not found: {self.macmon_cmd}")
            except Exception as e:
                logger.error(f"Error collecting metrics: {e}")
            time.sleep(self.sample_interval)

    def _collect_from_file_loop(self):
        if not self.json_file:
            logger.error("No JSON file provided for file-based mode")
            return
        last_mtime = None
        while self.collecting:
            try:
                st = os.stat(self.json_file)
                if last_mtime is None or st.st_mtime != last_mtime:
                    with open(self.json_file, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    last_mtime = st.st_mtime
                    if self.enrich_iostat:
                        try:
                            mb_s = self._read_iostat_total_mb_s()
                            if mb_s is not None:
                                data["disk_io_mb_s"] = mb_s
                        except Exception as e:
                            logger.debug(f"iostat enrichment failed: {e}")
                    self.latest_metrics = data
                    self.last_update = datetime.now()
            except FileNotFoundError:
                logger.warning(f"JSON file not found: {self.json_file}")
            except json.JSONDecodeError as e:
                logger.error(f"Failed to parse JSON file {self.json_file}: {e}")
            except Exception as e:
                logger.error(f"Error reading JSON file {self.json_file}: {e}")
            time.sleep(self.sample_interval)

    def _read_iostat_total_mb_s(self) -> Optional[float]:
        try:
            proc = subprocess.run(
                ["iostat", "-d", "-w", "1", "-c", "2"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if proc.returncode != 0:
                return None
            lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
            numeric_line = None
            for ln in reversed(lines):
                if "KB/t" in ln or "disk" in ln:
                    continue
                parts = ln.split()
                if any(ch.isdigit() for ch in ln) and len(parts) >= 3:
                    numeric_line = ln
                    break
            if not numeric_line:
                return None
            floats = []
            for v in numeric_line.split():
                try:
                    floats.append(float(v))
                except ValueError:
                    pass
            if len(floats) < 3:
                return None
            mb_s_values = [floats[i + 2] for i in range(0, len(floats) - 2, 3)]
            total_mb_s = sum(mb_s_values)
            return total_mb_s
        except Exception:
            return None

    def get_prometheus_metrics(self) -> str:
        if not self.latest_metrics:
            return "# No metrics available\n"
        output = []
        data = self.latest_metrics
        # CPU power
        output.append("# HELP mac_cpu_power_watts Mac CPU power consumption in watts")
        output.append("# TYPE mac_cpu_power_watts gauge")
        output.append(f"mac_cpu_power_watts {data.get('cpu_power', 0)}")
        # P-cores
        if 'pcpu_usage' in data and len(data['pcpu_usage']) >= 2:
            output.append("# HELP mac_pcpu_usage_percent Mac Performance CPU cores usage percentage")
            output.append("# TYPE mac_pcpu_usage_percent gauge")
            output.append(f"mac_pcpu_usage_percent {data['pcpu_usage'][1] * 100}")
            output.append("# HELP mac_pcpu_frequency_mhz Mac Performance CPU cores frequency in MHz")
            output.append("# TYPE mac_pcpu_frequency_mhz gauge")
            output.append(f"mac_pcpu_frequency_mhz {data['pcpu_usage'][0]}")
        # E-cores
        if 'ecpu_usage' in data and len(data['ecpu_usage']) >= 2:
            output.append("# HELP mac_ecpu_usage_percent Mac Efficiency CPU cores usage percentage")
            output.append("# TYPE mac_ecpu_usage_percent gauge")
            output.append(f"mac_ecpu_usage_percent {data['ecpu_usage'][1] * 100}")
            output.append("# HELP mac_ecpu_frequency_mhz Mac Efficiency CPU cores frequency in MHz")
            output.append("# TYPE mac_ecpu_frequency_mhz gauge")
            output.append(f"mac_ecpu_frequency_mhz {data['ecpu_usage'][0]}")
        # Combined CPU
        pcpu_usage = data.get('pcpu_usage', [0, 0])[1] if len(data.get('pcpu_usage', [])) >= 2 else 0
        ecpu_usage = data.get('ecpu_usage', [0, 0])[1] if len(data.get('ecpu_usage', [])) >= 2 else 0
        combined_cpu = ((pcpu_usage * 8) + (ecpu_usage * 4)) / 12 * 100
        output.append("# HELP mac_cpu_usage_percent Mac combined CPU usage percentage")
        output.append("# TYPE mac_cpu_usage_percent gauge")
        output.append(f"mac_cpu_usage_percent {combined_cpu}")
        # GPU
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
        # ANE
        ane_power = data.get('ane_power', 0)
        ane_max_power = 8.0
        ane_usage_percent = (ane_power / ane_max_power) * 100 if ane_max_power > 0 else 0
        output.append("# HELP mac_ane_power_watts Mac Apple Neural Engine power consumption in watts")
        output.append("# TYPE mac_ane_power_watts gauge")
        output.append(f"mac_ane_power_watts {ane_power}")
        output.append("# HELP mac_ane_usage_percent Mac Apple Neural Engine usage percentage")
        output.append("# TYPE mac_ane_usage_percent gauge")
        output.append(f"mac_ane_usage_percent {ane_usage_percent}")
        # Temps
        if 'temp' in data:
            temp_data = data['temp']
            output.append("# HELP mac_cpu_temperature_celsius Mac CPU average temperature in celsius")
            output.append("# TYPE mac_cpu_temperature_celsius gauge")
            output.append(f"mac_cpu_temperature_celsius {temp_data.get('cpu_temp_avg', 0)}")
            output.append("# HELP mac_gpu_temperature_celsius Mac GPU average temperature in celsius")
            output.append("# TYPE mac_gpu_temperature_celsius gauge")
            output.append(f"mac_gpu_temperature_celsius {temp_data.get('gpu_temp_avg', 0)}")
        # Memory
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
        # Power
        output.append("# HELP mac_system_power_watts Mac total system power consumption in watts")
        output.append("# TYPE mac_system_power_watts gauge")
        output.append(f"mac_system_power_watts {data.get('sys_power', 0)}")
        output.append("# HELP mac_all_power_watts Mac all components power consumption in watts")
        output.append("# TYPE mac_all_power_watts gauge")
        output.append(f"mac_all_power_watts {data.get('all_power', 0)}")
        output.append("# HELP mac_ram_power_watts Mac RAM power consumption in watts")
        output.append("# TYPE mac_ram_power_watts gauge")
        output.append(f"mac_ram_power_watts {data.get('ram_power', 0)}")
        # Static chip info
        if 'soc' in data:
            soc_data = data['soc']
            chip_name = soc_data.get('chip_name', 'unknown').replace(' ', '_')
            mac_model = soc_data.get('mac_model', 'unknown')
            output.append("# HELP mac_chip_info Mac chip information")
            output.append("# TYPE mac_chip_info gauge")
            output.append(
                f'mac_chip_info{{chip_name="{chip_name}",mac_model="{mac_model}",memory_gb="{soc_data.get("memory_gb", 0)}"}} 1'
            )
            output.append("# HELP mac_pcpu_cores Mac Performance CPU core count")
            output.append("# TYPE mac_pcpu_cores gauge")
            output.append(f"mac_pcpu_cores {soc_data.get('pcpu_cores', 0)}")
            output.append("# HELP mac_ecpu_cores Mac Efficiency CPU core count")
            output.append("# TYPE mac_ecpu_cores gauge")
            output.append(f"mac_ecpu_cores {soc_data.get('ecpu_cores', 0)}")
            output.append("# HELP mac_gpu_cores Mac GPU core count")
            output.append("# TYPE mac_gpu_cores gauge")
            output.append(f"mac_gpu_cores {soc_data.get('gpu_cores', 0)}")
        # Disk I/O
        if 'disk_io_mb_s' in data:
            bytes_per_s = float(data.get('disk_io_mb_s', 0)) * 1024 * 1024
            output.append("# HELP mac_disk_io_bytes_per_second Mac total disk I/O throughput (bytes/s)")
            output.append("# TYPE mac_disk_io_bytes_per_second gauge")
            output.append(f"mac_disk_io_bytes_per_second {bytes_per_s}")
        return "\n".join(output) + "\n"


class PrometheusHandler(BaseHTTPRequestHandler):
    def __init__(self, collector, *args, **kwargs):
        self.collector = collector
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self.path == "/metrics":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.end_headers()
            try:
                metrics = self.collector.get_prometheus_metrics()
                self.wfile.write(metrics.encode("utf-8"))
            except Exception as e:
                logger.error(f"Error generating metrics: {e}")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error: {e}".encode("utf-8"))
        elif self.path == "/json":
            try:
                payload = self.collector.latest_metrics or {}
                data = json.dumps(payload, ensure_ascii=False)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(data.encode("utf-8"))
            except Exception as e:
                logger.error(f"Error returning JSON: {e}")
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"Error: {e}".encode("utf-8"))
        elif self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            status = "OK" if self.collector.last_update else "No data"
            self.wfile.write(status.encode("utf-8"))
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format, *args):
        if "GET /metrics" not in (format % args):
            logger.info(format % args)


def create_handler(collector):
    def handler(*args, **kwargs):
        return PrometheusHandler(collector, *args, **kwargs)
    return handler


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Macmon Exporter (Prometheus + JSON)")
    parser.add_argument("--host", default=os.getenv("MACMON_EXPORTER_HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MACMON_EXPORTER_PORT", 9101)))
    parser.add_argument(
        "--mode",
        choices=["macmon", "file"],
        default=os.getenv("MACMON_INPUT_SOURCE", "macmon"),
        help="Metrics source: 'macmon' to invoke CLI, or 'file' to read JSON",
    )
    parser.add_argument("--json-file", default=os.getenv("MACMON_JSON_FILE"))
    parser.add_argument("--sample-interval", type=int, default=int(os.getenv("MACMON_SAMPLE_INTERVAL", 15)))
    parser.add_argument("--macmon-cmd", default=os.getenv("MACMON_CMD", "macmon"))
    parser.add_argument(
        "--no-iostat", action="store_true", help="Disable iostat enrichment (disk_io_mb_s)"
    )
    args = parser.parse_args()

    collector = MacmonCollector(
        mode=args.mode,
        json_file=args.json_file,
        sample_interval=args.sample_interval,
        macmon_cmd=args.macmon_cmd,
        enrich_iostat=not args.no_iostat,
    )

    metrics_thread = threading.Thread(target=collector.collect_metrics, daemon=True)
    metrics_thread.start()

    httpd = HTTPServer((args.host, args.port), create_handler(collector))

    logger.info(f"Macmon Exporter started on {args.host}:{args.port}")
    logger.info(f"Metrics: http://{args.host}:{args.port}/metrics")
    logger.info(f"JSON:    http://{args.host}:{args.port}/json")
    logger.info(f"Health:  http://{args.host}:{args.port}/health")

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        collector.collecting = False
        httpd.shutdown()
        logger.info("Exporter stopped")
