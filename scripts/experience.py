"""Interactive lab lifecycle, shared by the Linux process and Compose launchers."""
import threading
import time
from fleet.dashboard import start_dashboard
from fleet.experience import Experience


def serve_experience(lab, port):
    experience=Experience(lab.client,lab.nodes,docker_shell=hasattr(lab,"compose"),linux_sudo=getattr(lab,"sudo",False))
    http=start_dashboard(lab.client,port,experience=experience)
    t=threading.Thread(target=http.serve_forever,daemon=True)
    t.start()
    print('\nFleetOps | PRIVATE LOCAL SESSION',flush=True)
    print(f'Open: http://127.0.0.1:{http.server_port}/#{experience.token}',flush=True)
    print('Keep this terminal open. Ctrl+C stops the lab. Do not share the session URL.',flush=True)
    try:
        # A fresh lab has no task history. Collect real initial measurements once.
        experience.launch('discovery')
        while True:time.sleep(.5)
    except KeyboardInterrupt:
        pass
    finally:
        http.shutdown();http.server_close();t.join(timeout=2)
        experience.close()
