# macmon Exporter (Prometheus + JSON)

Exports Apple Silicon Mac metrics via Prometheus text and raw JSON using [macmon](https://github.com/vladkens/macmon).

## Quick Start

### Prerequisites
```bash
brew install macmon
```

### Direct Python
```bash
pip install prometheus_client
python3 macmon_exporter.py
```

### Docker (macOS-friendly)
macmon is a macOS binary; Docker runs a Linux VM on macOS. To support containers, this exporter can read metrics from a JSON file produced by a tiny host helper.

1) In one terminal, run the host JSON writer:
```bash
./macmon-json-writer.sh  # requires macmon in PATH (/opt/homebrew/bin)
```

2) In another terminal:
```bash
docker compose up -d --build
```

## Usage

- Prometheus metrics: `http://localhost:9101/metrics`
- Raw JSON (for tools like cosmotop): `http://localhost:9101/json`
- Uses `macmon` CLI tool to collect Apple Silicon metrics
- Provides comprehensive CPU, GPU, NPU/ANE, memory and temperature metrics
- Requires macOS with Apple Silicon (M1/M2/M3/M4)

## Metrics

### CPU Metrics
- `mac_cpu_power_watts`: CPU power consumption in watts
- `mac_cpu_usage_percent`: Combined CPU usage percentage (P-cores + E-cores weighted)
- `mac_cpu_temperature_celsius`: CPU average temperature
- `mac_pcpu_usage_percent`: Performance CPU cores usage percentage
- `mac_pcpu_frequency_mhz`: Performance CPU cores frequency in MHz
- `mac_ecpu_usage_percent`: Efficiency CPU cores usage percentage  
- `mac_ecpu_frequency_mhz`: Efficiency CPU cores frequency in MHz

### GPU Metrics
- `mac_gpu_power_watts`: GPU power consumption in watts
- `mac_gpu_usage_percent`: GPU usage percentage
- `mac_gpu_frequency_mhz`: GPU frequency in MHz
- `mac_gpu_temperature_celsius`: GPU average temperature

### Neural Engine (ANE) Metrics
- `mac_ane_power_watts`: Apple Neural Engine power consumption in watts
- `mac_ane_usage_percent`: Apple Neural Engine usage percentage (calculated as power/8W * 100)

### Memory Metrics
- `mac_memory_usage_percent`: RAM usage percentage
- `mac_memory_usage_bytes`: RAM usage in bytes
- `mac_memory_total_bytes`: Total RAM in bytes

### System Metrics
- `mac_system_power_watts`: Total system power consumption in watts

## Tools

- `macmon_exporter.py`: Prometheus exporter service
- `health_check.py`: Health check endpoint tester

## Configuration

Environment variables:
- `MACMON_EXPORTER_HOST` (default `0.0.0.0`)
- `MACMON_EXPORTER_PORT` (default `9101`)
- `MACMON_INPUT_SOURCE` (`macmon` or `file`; default `macmon`)
- `MACMON_JSON_FILE` (path to JSON file when `file` mode)
- `MACMON_SAMPLE_INTERVAL` (seconds; default `15`)
- `MACMON_CMD` (macmon binary; default `macmon`)

Host JSON writer env:
- `MACMON_BIN` (default `macmon`)
- `MACMON_JSON_PATH` (default `./macmon.json`)
- `MACMON_INTERVAL` (default `5`)

## Features

- Prometheus at `/metrics` and raw JSON at `/json`
- Apple Silicon metrics: CPU (P/E cores), GPU, ANE, memory, temperature, power
- No sudo required
- Docker support using file-based input
- Health endpoint at `/health`

## Compatibility

- macOS with Apple Silicon (M1, M1 Pro, M1 Max, M1 Ultra, M2, M2 Pro, M2 Max, M2 Ultra, M3, M3 Pro, M3 Max, M4, M4 Pro, M4 Max)
- Requires macmon to be installed and accessible

## License

MIT License
