"""Loopback metrics integration check and synthetic incident recovery.
Run python validate_scrape.py. If Prometheus is installed locally, use
prometheus --config.file=prometheus.local.yml --web.listen-address=127.0.0.1:9090
while InfraWatch is listening at 127.0.0.1:8080. Query infrawatch_open_incidents.
No claim of Prometheus engine integration unless actually run.
"""
import json
import tempfile
from pathlib import Path
from threading import Thread
from urllib.request import urlopen,Request
import unittest
from infrawatch.core import Monitor
from infrawatch.server import DashboardServer

class ScrapeTests(unittest.TestCase):
    def test_real_http_scrape_recovery(self):
        with tempfile.TemporaryDirectory() as area:
            monitor=Monitor(str(Path(area)/"lab.db"))
            server=DashboardServer(("127.0.0.1",0),monitor)
            thread=Thread(target=server.serve_forever,daemon=True);thread.start()
            base=f"http://127.0.0.1:{server.server_address[1]}"
            try:
                counts=[]
                for _ in range(5):
                    req=Request(base+"/api/tick",data=b"",headers={"X-InfraWatch-Action":"run-checks"},method="POST")
                    with urlopen(req,timeout=3) as response:self.assertEqual(response.status,200)
                    with urlopen(base+"/metrics",timeout=3) as response:
                        self.assertIn("version=0.0.4",response.headers["Content-Type"])
                        lines=response.read().decode().splitlines()
                    with urlopen(base+"/api/state",timeout=3) as response:state=json.load(response)
                    metric=next(line for line in lines if line.startswith("infrawatch_open_incidents "))
                    count=int(metric.split()[1]);counts.append(count)
                    self.assertEqual(count,state["active_incidents"])
                    self.assertEqual(len([line for line in lines if line.startswith("infrawatch_service_reachable{")]),3)
                self.assertGreater(max(counts),0);self.assertEqual(counts[-1],0)
            finally:
                server.shutdown();server.server_close();thread.join();monitor.close()

if __name__=="__main__":unittest.main()
