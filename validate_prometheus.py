"""Run a disposable local Prometheus engine against an ephemeral InfraWatch server.
Requires a local Prometheus binary on PATH, no external targets or account.
"""
import json
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path
from threading import Thread
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from infrawatch.core import Monitor
from infrawatch.server import DashboardServer

def wait_for(base, expected, timeout=25):
    deadline=time.monotonic()+timeout
    url=base+"/api/v1/query?"+urlencode({"query":"infrawatch_open_incidents"})
    while time.monotonic()<deadline:
        try:
            with urlopen(url,timeout=2) as response:result=json.load(response)
            values=result["data"]["result"]
            if result["status"]=="success" and len(values)==1 and float(values[0]["value"][1])==expected:return
        except (OSError,ValueError,KeyError):pass
        time.sleep(.5)
    raise AssertionError(f"Prometheus did not ingest {expected} open incidents")

def main():
    binary=shutil.which("prometheus")
    if not binary:raise SystemExit("Prometheus binary required")
    with tempfile.TemporaryDirectory(prefix="infrawatch-scrape-") as area:
        root=Path(area);monitor=Monitor(str(root/"lab.sqlite3"))
        server=DashboardServer(("127.0.0.1",0),monitor)
        thread=Thread(target=server.serve_forever,daemon=True);thread.start()
        try:
            target=f"127.0.0.1:{server.server_address[1]}"
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            config=root/"scrape.yml"
            config.write_text(f"global:\n  scrape_interval: 1s\n  scrape_timeout: 1s\nscrape_configs:\n  - job_name: infrawatch\n    static_configs:\n      - targets: ['{target}']\n")
            with (root/"prometheus.log").open("wb") as log:
                proc=subprocess.Popen([binary,f"--config.file={config}",f"--storage.tsdb.path={root/'tsdb'}",f"--web.listen-address=127.0.0.1:{port}","--storage.tsdb.retention.time=1h"],stdout=log,stderr=log)
                try:
                    observed=[]
                    for _ in range(5):
                        with urlopen(Request("http://"+target+"/api/tick",data=b"",headers={"X-InfraWatch-Action":"run-checks"},method="POST"),timeout=3) as res:
                            assert res.status==200
                        with urlopen("http://"+target+"/api/state",timeout=3) as res:state=json.load(res)
                        count=state["active_incidents"]
                        wait_for(f"http://127.0.0.1:{port}",count)
                        observed.append(count)
                        print(f"Prometheus ingested open incidents: {count}",flush=True)
                    assert max(observed)>0 and observed[-1]==0,observed
                finally:
                    proc.terminate()
                    try:proc.wait(timeout=5)
                    except subprocess.TimeoutExpired:proc.kill();proc.wait()
        finally:
            server.shutdown();server.server_close();thread.join();monitor.close()
if __name__=="__main__":main()
