#!/usr/bin/env python3
"""
Health check for macmon Prometheus Exporter
"""

import sys
import requests
import os

def main():
    port = int(os.environ.get('MACMON_EXPORTER_PORT', 9101))
    url = f"http://localhost:{port}/health"
    
    try:
        response = requests.get(url, timeout=5)
        if response.status_code == 200 and response.text.strip() == "OK":
            print("✅ macmon-prometheus-exporter is healthy")
            sys.exit(0)
        else:
            print(f"❌ Health check failed: {response.status_code} {response.text}")
            sys.exit(1)
    except requests.exceptions.RequestException as e:
        print(f"❌ Health check failed: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()