"""Chromium checks for the Fieldlink landing page and application handoff."""
import base64

from windows_mqtt_smoke import process, wait_for


def check_landing(command, js, text, origin, simulator, env, tmp, screenshot_dir):
    screenshot_dir.mkdir(parents=True, exist_ok=True)

    def viewport(width, height, mobile):
        command("Emulation.setDeviceMetricsOverride", width=width, height=height,
                deviceScaleFactor=1, mobile=mobile)

    def screenshot(name):
        content = command("Page.getLayoutMetrics")["cssContentSize"]
        image = command("Page.captureScreenshot", format="png", captureBeyondViewport=True,
                        clip={"x": 0, "y": 0, "width": content["width"],
                              "height": content["height"], "scale": 1})
        (screenshot_dir / name).write_bytes(base64.b64decode(image["data"]))

    viewport(1440, 1000, False)
    command("Emulation.setEmulatedMedia", features=[{"name":"prefers-reduced-motion", "value":"no-preference"}])
    command("Page.navigate", url=origin)
    wait_for(lambda: "A Thousand" in text("#hero-title"))
    wait_for(lambda: js("document.querySelector('.hero-vehicle img')?.naturalWidth === 960"))
    wait_for(lambda: js("document.querySelector('.hero-scene').classList.contains('is-moving')"))
    wait_for(lambda: "Synthetic test datasets" in text("#landing-benchmarks"))
    assert "historical physical" in text("#landing-benchmarks")
    assert js("document.documentElement.scrollWidth <= innerWidth + 1")
    assert js("Array.from(document.querySelectorAll('.doodle-strip img')).every(img => img.complete && img.naturalWidth > 0)")
    with process(simulator[:-4] + ["--count", "4", "--interval", ".6"], tmp / "landing-simulator.log", env) as sender:
        wait_for(lambda: text("#landing-live-status") == "Live")
        assert text("#landing-source") == "SIMULATED"
        assert "No physical device is online" in text("#landing-live-note")
        assert sender.wait(timeout=10) == 0
    wait_for(lambda: text("#landing-live-status") == "Offline")
    assert "Unavailable" in text("#landing-motion-values")
    # Capture the actual page with a clearly labelled simulated device; freeze decorative motion.
    command("Emulation.setEmulatedMedia", features=[{"name":"prefers-reduced-motion", "value":"reduce"}])
    wait_for(lambda: js("getComputedStyle(document.querySelector('.hero-vehicle img')).animationName === 'none'"))
    screenshot("fieldlink-home-desktop.png")

    viewport(390, 850, True)
    assert js("innerWidth === 390 && document.documentElement.scrollWidth <= 391")
    assert js("document.querySelector('.hero-vehicle img').getBoundingClientRect().width > 140")
    screenshot("fieldlink-home-mobile.png")

    # Browser-only fixture exercises physical labelling and zero versus missing axes.
    # This never publishes a physical identity to MQTT or changes the database.
    prototype = command("Runtime.evaluate", expression="WebSocket.prototype")["result"]["objectId"]
    sockets = command("Runtime.queryObjects", prototypeObjectId=prototype)["objects"]["objectId"]
    delivery = command("Runtime.callFunctionOn", objectId=sockets, returnByValue=True, functionDeclaration="""
      function() {
        const socket = this.find(item => item.readyState === WebSocket.OPEN);
        if (!socket) return false;
        socket.dispatchEvent(new MessageEvent('message',{data:JSON.stringify({
          type:'telemetry',device:{device_id:'ESP32-FIXTURE',simulated:false,status:'online',
            last_seen:new Date().toISOString(),latest_reading:{accel_x_m_s2:0,gyro_y_rad_s:2.5}}
        })}));
        return true;
      }
    """)
    assert delivery["result"].get("value"), delivery
    wait_for(lambda: text("#landing-source") == "PHYSICAL")
    values = js("Array.from(document.querySelectorAll('.preview-axis strong'), node => node.textContent)")
    assert values[0] == "0" and values[1] == "Unavailable" and values[4] == "2.5"

    # Verify that the CTA and all six existing workspaces still resolve and render.
    js("document.querySelector('.hero .button-primary').click()")
    wait_for(lambda: js("location.pathname === '/' && location.search === '?workspace=overview'") and
             "Vehicle, in context." in text("#page-title"))
    paths = {"/overview": "#studio-device", "/live": "#studio-motion-chart", "/motion": "#studio-variance",
             "/ract": "#studio-blocks", "/explorer": "#studio-inspection",
             "/diagnostics": "#invalid-count"}
    for path, selector in paths.items():
        command("Page.navigate", url=origin + path)
        wait_for(lambda: js(f"location.pathname === {path!r} && Boolean(document.querySelector({selector!r}))"))
        assert js("document.querySelectorAll('.topbar nav a').length === 6 && !!document.querySelector('#studio-device')")
    print("PASS: 1440px and 390px landing, artwork, reduced motion, real simulator WebSocket, physical-label fixture and six workspace routes")
