// In-page instrumentation for the chart rendering benchmark. Injected with
// Playwright's add_init_script, so it runs before any page script.
//
// Times are performance.now() values, i.e. milliseconds since navigation
// start of the document.
(() => {
  const P = {
    lt: [], // [startTime, duration] of every long task (>50 ms)
    loaf: [], // [startTime, duration, blockingDuration] of long animation frames
    msgs: [], // [arrivalTime, bytes] of every websocket message
    gaps: [], // [frameTime, gap] for rAF intervals > 50 ms
    draws2d: 0, // canvas 2D draw calls (fill/stroke/clearRect/...)
    drawsGl: 0, // WebGL draw calls (drawArrays/drawElements/...)
    firstDraw: 0, // rAF time of the first frame that had any draw call
    lastDraw: 0, // rAF time of the last frame that had any draw call
    frames: 0,
    firstFrame: 0,
    lastFrame: 0,
    wsCreated: 0,
    wsOpen: 0,
    clicks: [],
    lib: null,
    phase: "load",
    phaseStart: 0,
    expectSeed: null,
    present: false,
    presentDetected: 0, // when the DOM predicate first held
    tPresent: 0, // presentDetected + double rAF (content painted)
    marker: null,
    tMarker: 0,
    error: null,
    hooks: true,
  }
  window.__perf = P

  const params = new URLSearchParams(location.search)
  P.lib = params.get("lib")
  P.hooks = params.get("nohooks") !== "1"
  P.noraf = params.get("noraf") === "1"

  try {
    new PerformanceObserver(list => {
      for (const e of list.getEntries()) P.lt.push([e.startTime, e.duration])
    }).observe({ type: "longtask", buffered: true })
  } catch (e) {
    P.ltError = String(e)
  }
  try {
    new PerformanceObserver(list => {
      for (const e of list.getEntries())
        P.loaf.push([e.startTime, e.duration, e.blockingDuration])
    }).observe({ type: "long-animation-frame", buffered: true })
  } catch (e) {
    P.loafError = String(e)
  }

  // Draw-call detection. Each wrapper only sets a flag and bumps a counter;
  // the rAF loop below turns the flag into "a frame with draws happened".
  let dirty = false
  const wrap = (proto, names, counter) => {
    if (!proto) return
    for (const name of names) {
      const orig = proto[name]
      if (typeof orig !== "function") continue
      proto[name] = function () {
        dirty = true
        P[counter]++
        return orig.apply(this, arguments)
      }
    }
  }
  if (P.hooks) {
    wrap(
      window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype,
      ["fill", "stroke", "fillRect", "clearRect", "strokeRect", "drawImage", "fillText", "putImageData"],
      "draws2d"
    )
    const glNames = ["drawArrays", "drawElements", "clear"]
    wrap(window.WebGLRenderingContext && WebGLRenderingContext.prototype, glNames, "drawsGl")
    wrap(
      window.WebGL2RenderingContext && WebGL2RenderingContext.prototype,
      [...glNames, "drawArraysInstanced", "drawElementsInstanced"],
      "drawsGl"
    )
  }

  let prev = 0
  const loop = t => {
    const now = performance.now()
    P.frames++
    if (!P.firstFrame) P.firstFrame = now
    P.lastFrame = now
    if (prev && t - prev > 50) P.gaps.push([now, t - prev])
    prev = t
    if (dirty) {
      dirty = false
      if (!P.firstDraw) P.firstDraw = now
      P.lastDraw = now
    }
    requestAnimationFrame(loop)
  }
  if (P.noraf) {
    // No permanent rAF loop (it makes the browser render a frame every
    // vsync); poll the draw flag instead. Frame gaps are not measured.
    setInterval(() => {
      if (dirty) {
        dirty = false
        const now = performance.now()
        if (!P.firstDraw) P.firstDraw = now
        P.lastDraw = now
      }
    }, 50)
  } else {
    requestAnimationFrame(loop)
  }

  // Record every websocket message (Streamlit sends one ForwardMsg per message).
  const NativeWS = window.WebSocket
  class TimedWebSocket extends NativeWS {
    constructor(...args) {
      super(...args)
      P.wsCreated = performance.now()
      this.addEventListener("open", () => {
        P.wsOpen = performance.now()
      })
      this.addEventListener("message", e => {
        const d = e.data
        const n = d instanceof ArrayBuffer ? d.byteLength : d && d.size !== undefined ? d.size : d ? d.length : 0
        P.msgs.push([performance.now(), n])
      })
    }
  }
  window.WebSocket = TimedWebSocket

  window.addEventListener(
    "click",
    () => {
      P.clicks.push(performance.now())
    },
    true
  )

  const CHART_TESTIDS = {
    plotly: "stPlotlyChart",
    echarts: "stEChartsChart",
    altair: "stVegaLiteChart",
  }

  const chartPresent = () => {
    const lib = P.lib
    if (lib === "echarts") {
      const el = document.querySelector('[data-testid="stEChartsChart"]')
      if (!el || el.getAttribute("aria-busy") !== "false") return false
      const c = el.querySelector("canvas")
      return !!c && c.width > 0 && (P.draws2d > 0 || !P.hooks)
    }
    if (lib === "plotly") {
      const el = document.querySelector('[data-testid="stPlotlyChart"]')
      if (!el) return false
      if (el.querySelector(".main-svg .cartesianlayer g.trace")) return true
      const gl = el.querySelector("canvas.gl-canvas")
      return !!gl && (P.drawsGl > 0 || !P.hooks)
    }
    if (lib === "altair") {
      const el = document.querySelector('[data-testid="stVegaLiteChart"]')
      if (!el) return false
      if (el.querySelector("svg.marks g.mark-line path, svg.marks g.mark-symbol path, svg.marks g.mark-rect path"))
        return true
      const c = el.querySelector("canvas.marks")
      return !!c && c.width > 0 && (P.draws2d > 0 || !P.hooks)
    }
    return true // baseline: the marker alone counts
  }

  const readMarker = () => {
    for (const el of document.querySelectorAll('[data-testid="stText"]')) {
      const txt = el.textContent || ""
      if (txt.startsWith("PERF_MARKER")) return txt
    }
    return null
  }

  const readError = () => {
    const ex = document.querySelector('[data-testid="stException"], [data-testid="stEChartsChartError"]')
    if (ex) return (ex.textContent || "exception").slice(0, 300)
    const dlg = document.querySelector('[role="dialog"]')
    if (dlg && /error|disconnect|connection/i.test(dlg.textContent || "")) return ("dialog: " + dlg.textContent).slice(0, 300)
    return null
  }

  const markPresent = () => {
    P.presentDetected = performance.now()
    P.present = true
    requestAnimationFrame(() =>
      requestAnimationFrame(() => {
        P.tPresent = performance.now()
      })
    )
  }

  const check = () => {
    if (!P.error) P.error = readError()
    const marker = readMarker()
    if (marker && marker !== P.marker) {
      const m = marker.match(/seed=(\d+)/)
      const seed = m ? Number(m[1]) : null
      if (P.phase === "load" || seed === P.expectSeed) {
        P.marker = marker
        P.tMarker = performance.now()
      }
    }
    if (P.present) return
    if (P.phase === "load") {
      if (P.marker && chartPresent()) markPresent()
    } else if (P.marker && P.tMarker >= P.phaseStart && chartPresent()) {
      markPresent()
    }
  }
  setInterval(check, 25)

  // End of the last long task or long animation frame (main-thread busy).
  const lastBusy = since => {
    let last = since
    for (const [s, d] of P.lt) if (s + d > last) last = s + d
    for (const [s, d] of P.loaf) if (s + d > last) last = s + d
    return last
  }
  const lastGap = since => {
    let last = since
    for (const [t] of P.gaps) if (t > last) last = t
    return last
  }

  P.status = () => {
    const busy = lastBusy(P.phaseStart)
    const gap = lastGap(P.phaseStart)
    const draw = Math.max(P.lastDraw, P.phaseStart)
    return {
      now: performance.now(),
      present: P.present,
      tPresent: P.tPresent,
      error: P.error,
      marker: P.marker,
      lastBusy: busy,
      lastGap: gap,
      lastDraw: draw,
      lastActivity: Math.max(busy, gap, draw),
    }
  }

  P.armUpdate = seed => {
    P.phase = "update"
    P.expectSeed = seed
    P.present = false
    P.tPresent = 0
    P.presentDetected = 0
    P.phaseStart = performance.now()
  }

  P.markNow = () => performance.now()

  P.dump = () => {
    const res = performance
      .getEntriesByType("resource")
      .filter(e => e.startTime > (P.wsCreated || 1e12))
      .map(e => [e.name.split("/").pop(), e.startTime, e.responseEnd, e.transferSize, e.decodedBodySize])
    const nav = performance.getEntriesByType("navigation")[0]
    return {
      lt: P.lt,
      loaf: P.loaf,
      msgs: P.msgs,
      gaps: P.gaps,
      draws2d: P.draws2d,
      drawsGl: P.drawsGl,
      firstDraw: P.firstDraw,
      lastDraw: P.lastDraw,
      frames: P.frames,
      firstFrame: P.firstFrame,
      lastFrame: P.lastFrame,
      wsCreated: P.wsCreated,
      wsOpen: P.wsOpen,
      clicks: P.clicks,
      presentDetected: P.presentDetected,
      tPresent: P.tPresent,
      tMarker: P.tMarker,
      marker: P.marker,
      error: P.error,
      phaseStart: P.phaseStart,
      resources: res,
      domContentLoaded: nav ? nav.domContentLoadedEventEnd : null,
      loadEventEnd: nav ? nav.loadEventEnd : null,
      ltError: P.ltError || null,
      loafError: P.loafError || null,
      chartTestId: CHART_TESTIDS[P.lib] || null,
    }
  }
})()
