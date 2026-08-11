import os
import signal
import asyncio
import time
from aiohttp import web
from routes import (
    handle_index, handle_data, handle_post,
    handle_get_settings, handle_post_settings,
    handle_cpu_temp,
    load_settings, save_settings
)
import gpio_control
import water_logic

DIST_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dist")

app = web.Application()
app.router.add_get("/", handle_index)
app.router.add_get("/api/data", handle_data)
app.router.add_get("/api/settings", handle_get_settings)
app.router.add_post("/data", handle_post)
app.router.add_post("/api/settings", handle_post_settings)
app.router.add_get("/api/cpu-temp", handle_cpu_temp)
app.router.add_static("/assets/", os.path.join(DIST_DIR, "assets"))


async def auto_control_loop():
    while True:
        await asyncio.sleep(1)
        try:
            settings = load_settings()
            from routes import last_heartbeat, HEARTBEAT_TIMEOUT
            connected = (time.time() - last_heartbeat) < HEARTBEAT_TIMEOUT
            if not connected:
                water_logic.emergency_stop()
            else:
                changed = water_logic.apply_control_logic(settings)
                if changed:
                    save_settings(settings)
        except Exception:
            pass


async def on_startup(app):
    app['control_task'] = asyncio.create_task(auto_control_loop())


async def on_shutdown(app):
    task = app.get('control_task')
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    gpio_control.cleanup()


app.on_startup.append(on_startup)
app.on_shutdown.append(on_shutdown)

if __name__ == "__main__":
    try:
        print("\n")
        print("\033[1;36m╔══════════════════════════════════════════╗")
        print("\033[1;36m║\033[1;33m      💧 Water Tank Monitor Server       \033[1;36m║")
        print("\033[1;36m╠══════════════════════════════════════════╣")
        print("\033[1;36m║\033[1;32m  ✓ Server running on port 80            \033[1;36m║")
        print("\033[1;36m║\033[1;32m  ✓ http://0.0.0.0:80                   \033[1;36m║")
        print("\033[1;36m║\033[1;32m  ✓ Press CTRL+C to quit                \033[1;36m║")
        print("\033[1;36m╚══════════════════════════════════════════╝")
        print("\033[0m\n")
        web.run_app(app, host="0.0.0.0", port=80)
    finally:
        gpio_control.cleanup()
