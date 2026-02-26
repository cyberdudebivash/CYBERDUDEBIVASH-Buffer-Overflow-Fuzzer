import socket
import logging
import threading
import queue
import time
import random
import struct
import yaml
import json
import pandas as pd
import matplotlib.pyplot as plt
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas
from argparse import ArgumentParser
from datetime import datetime
import requests  # For Sentinel IOC pull

# ──────────────────────────────────────────────────────────────────────────────
# CYBERDUDEBIVASH® Signature
__author__ = "Bivash Kumar, CYBERDUDEBIVASH® Founder"
__version__ = "1.0 Premium Enterprise Edition"
__license__ = "CYBERDUDEBIVASH® Commercial License"
__copyright__ = "© 2026 CYBERDUDEBIVASH® All Rights Reserved"
# ──────────────────────────────────────────────────────────────────────────────

# Production logging (UTF-8 safe)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(threadName)s - %(message)s',
    handlers=[logging.FileHandler("buffer_overflow_fuzz.log", encoding='utf-8')]
)

class CyberDudeBivashBufferFuzzer:
    def __init__(self, config_file='config.yaml'):
        self.config = self.load_config(config_file)
        self.patterns = self.config.get('patterns', [b'A', b'B', b'\x00'])
        # Ensure all patterns are bytes
        self.patterns = [p if isinstance(p, bytes) else p.encode('latin1') for p in self.patterns]
        
        self.buffer_size = self.config.get('buffer_size', 2048)
        self.step = self.config.get('step', 50)
        self.threads = self.config.get('threads', 8)
        self.rate_limit = self.config.get('rate_limit', 0.3)
        self.socket_timeout = self.config.get('socket_timeout', 10)
        self.results = []
        self.lock = threading.Lock()
        self.ioc_source = self.config.get('ioc_source', 'https://intel.cyberdudebivash.com/live-feed.json')

    def load_config(self, file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                return yaml.safe_load(f) or {}
        except FileNotFoundError:
            logging.warning("Config file not found. Using defaults.")
            return {}
        except Exception as e:
            logging.error(f"Failed to load config: {e}")
            raise

    def fetch_iocs_from_sentinel(self):
        try:
            response = requests.get(self.ioc_source, timeout=10)
            if response.status_code == 200:
                data = response.json()
                ips = []
                for adv in data.get('advisories', []):
                    if 'IP' in adv.get('ioc_type', '') and 'Tenda' in adv.get('title', ''):
                        ips.append(adv.get('ioc'))
                logging.info(f"Fetched {len(ips)} Tenda-related IP IOCs from Sentinel APEX.")
                return ips
            logging.error(f"IOC fetch failed: HTTP {response.status_code}")
        except Exception as e:
            logging.error(f"IOC fetch error: {e}")
        return []

    def generate_pattern(self, length):
        pattern = b''
        for _ in range(length):
            byte_pattern = random.choice(self.patterns)
            repeat = random.randint(1, 4)  # more variation
            pattern += byte_pattern * repeat
        pattern += struct.pack("!I", 0xdeadbeef)  # canary
        return pattern

    def fuzz_target(self, target_ip, port):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            s.settimeout(self.socket_timeout)
            s.connect((target_ip, port))
            logging.info(f"Connected to {target_ip}:{port}")
            
            baseline_time = None
            for length in range(self.step, self.buffer_size + 1, self.step):
                pattern = self.generate_pattern(length)
                s.send(pattern)
                
                start = time.time()
                try:
                    response = s.recv(4096)
                    resp_time = time.time() - start
                except socket.timeout:
                    resp_time = time.time() - start
                    response = b''
                
                if baseline_time is None:
                    baseline_time = resp_time
                
                if not response or resp_time > baseline_time * 3:  # significant delay or disconnect
                    conf = 90 if not response else 70
                    with self.lock:
                        self.results.append({
                            'ip': target_ip,
                            'port': port,
                            'length': length,
                            'confidence': conf,
                            'status': 'crash detected',
                            'resp_time': resp_time
                        })
                    logging.warning(f"CRASH DETECTED at {target_ip}:{port} - Length: {length} (Conf: {conf}%)")
                    break
                
                time.sleep(self.rate_limit)
            
            s.close()
            logging.info(f"Fuzzing completed for {target_ip}:{port} - no crash detected")
        except Exception as e:
            logging.error(f"Fuzz failed for {target_ip}:{port}: {str(e)}")

    def run_fuzz(self, targets):
        task_queue = queue.Queue()
        for target in targets:
            task_queue.put(target)

        def worker():
            while not task_queue.empty():
                target = task_queue.get()
                ip = target.get('ip')
                port = target.get('port', 80)
                self.fuzz_target(ip, port)
                task_queue.task_done()

        threads = []
        for _ in range(self.threads):
            t = threading.Thread(target=worker)
            t.start()
            threads.append(t)
        task_queue.join()
        for t in threads:
            t.join()

    def generate_report(self, format='pdf'):
        if not self.results:
            logging.info("No crashes found. No reports generated.")
            return

        df = pd.DataFrame(self.results)
        ts = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

        if format == 'pdf':
            c = canvas.Canvas(f"buffer_fuzz_report_{ts}.pdf", pagesize=letter)
            y = 750
            c.drawString(100, y, "CYBERDUDEBIVASH Buffer Overflow Fuzzer Report")
            y -= 40
            for _, row in df.iterrows():
                line = f"{row['ip']}:{row['port']} - Len: {row['length']} - Conf: {row['confidence']}%"
                c.drawString(100, y, line)
                y -= 20
                if y < 50:
                    c.showPage()
                    y = 750
            c.save()
        
        plt.figure(figsize=(10, 6))
        df['confidence'].plot(kind='bar')
        plt.title('Crash Confidence Scores')
        plt.xlabel('Detection Index')
        plt.ylabel('Confidence (%)')
        plt.savefig(f"buffer_fuzz_heatmap_{ts}.png")
        logging.info("Report and heatmap generated.")

# ──────────────────────────────────────────────────────────────────────────────
# CLI Interface
# ──────────────────────────────────────────────────────────────────────────────
def main():
    parser = ArgumentParser(description="CYBERDUDEBIVASH Buffer Overflow Fuzzer Premium")
    parser.add_argument('--config', default='config.yaml', help='Config file')
    parser.add_argument('--targets', help='JSON targets file')
    parser.add_argument('--ioc', action='store_true', help='Fetch targets from Sentinel IOCs')
    parser.add_argument('--report', default='pdf', choices=['pdf'])
    args = parser.parse_args()

    fuzzer = CyberDudeBivashBufferFuzzer(args.config)
    
    if args.ioc:
        ips = fuzzer.fetch_iocs_from_sentinel()
        targets = [{'ip': ip, 'port': 80} for ip in ips]
    elif args.targets:
        try:
            with open(args.targets, 'r', encoding='utf-8') as f:
                targets = json.load(f)
        except Exception as e:
            logging.error(f"Failed to load targets: {e}")
            return
    else:
        logging.error("No targets provided. Use --targets or --ioc.")
        return
    
    fuzzer.run_fuzz(targets)
    fuzzer.generate_report(args.report)

if __name__ == "__main__":
    main()