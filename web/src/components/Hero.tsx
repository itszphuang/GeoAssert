import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Pause, Play, RotateCcw } from 'lucide-react'
import { asset, fmt } from '../data'
import { film, primaryLink } from '../types/release'
import { navigate } from '../routes'

type Connection = EventTarget & {
  saveData?: boolean
  metered?: boolean
  effectiveType?: string
  type?: string
}
function canAuto() {
  const c = (navigator as Navigator & { connection?: Connection }).connection
  return (
    !matchMedia('(prefers-reduced-motion: reduce)').matches &&
    !c?.saveData &&
    !c?.metered &&
    c?.type !== 'cellular' &&
    !['slow-2g', '2g', '3g'].includes(c?.effectiveType ?? '')
  )
}
function Summary({ error = false }: { error?: boolean }) {
  const steps = (
    <ol>
      <li>
        At R{film.initial} the right bore stops above the gallery. The full-length probe finds{' '}
        {fmt(film.before)} {film.unit} of stock.
      </li>
      <li>
        R{film.rejected} narrows the gallery and is rejected. R{film.selected} starts from R{film.parent} and
        removes the depth limit.
        <code>{film.patch.join('\n')}</code>
      </li>
      <li>
        The same terminal probe reads {fmt(film.after)} {film.unit}. R{film.selected} passes {film.passed}/
        {film.required} required checks.
      </li>
    </ol>
  )
  if (error)
    return (
      <div className="filmError" role="status" id="film-summary">
        <strong>Film unavailable</strong>
        {steps}
        <a
          href={location.pathname + primaryLink}
          onClick={(e) => {
            e.preventDefault()
            navigate(primaryLink)
          }}
        >
          Inspect in Studio <ArrowRight />
        </a>
      </div>
    )
  return (
    <div id="film-summary" className="sr-only">
      {steps}
    </div>
  )
}

function timecode(frame: number) {
  return '0:' + String(Math.floor(frame / film.fps)).padStart(2, '0')
}
function Showreel() {
  const ref = useRef<HTMLVideoElement>(null)
  const stage = useRef<HTMLDivElement>(null)
  const [position, seek] = useState(0),
    [playing, playingNow] = useState(false)
  const [mounted, mount] = useState(() => !location.hash || location.hash === '#home')
  const [firstFrame, showFrame] = useState(false),
    [failed, fail] = useState(false)
  const [lostPoster, losePoster] = useState(false),
    [blocked, block] = useState(false)
  const [retry, again] = useState(0)
  const action = useRef<() => void>(() => {})
  useEffect(() => {
    const video = ref.current!
    let visible = false,
      manual = false,
      user = false,
      disposed = false,
      busy = false,
      attempt = 0
    const motion = matchMedia('(prefers-reduced-motion: reduce)')
    const connection = (navigator as Navigator & { connection?: Connection }).connection
    const mobile = matchMedia('(max-width: 700px)').matches
    const formats = [
      ['webm', 'video/webm; codecs="vp9"'],
      ['mp4', 'video/mp4; codecs="avc1.64002A"'],
    ].filter(([, type]) => video.canPlayType(type))
    if (formats.length === 0) formats.push(['mp4', 'video/mp4'])
    let src = 0,
      raf = 0
    const sync = () => seek(Math.min(film.frames - 1, Math.floor(video.currentTime * film.fps)))
    function loop() {
      sync()
      if (!video.paused && !disposed) raf = requestAnimationFrame(loop)
    }
    function pause() {
      attempt++
      busy = false
      video.pause()
      playingNow(false)
      cancelAnimationFrame(raf)
    }
    function stop() {
      manual = true
      pause()
      showFrame(false)
      fail(true)
    }
    function fallback() {
      if (disposed) return
      pause()
      showFrame(false)
      if (++src >= formats.length) {
        stop()
        return
      }
      video.removeAttribute('src')
      start()
    }
    function start() {
      if (disposed || !visible || document.hidden || manual || busy || !video.paused || (!user && !canAuto()))
        return
      if (!video.getAttribute('src')) {
        video.src = asset('media/showreel' + (mobile ? '-mobile' : '') + '.' + formats[src][0])
      }
      const token = ++attempt
      busy = true
      video.muted = true
      video
        .play()
        .catch((e: DOMException) => {
          if (disposed || token !== attempt) return
          if (e.name === 'NotAllowedError') {
            manual = true
            block(true)
            pause()
            showFrame(false)
          } else if (e.name === 'NotSupportedError' || video.error) {
            if (!video.error) fallback()
          } else if (e.name !== 'AbortError') stop()
        })
        .finally(() => {
          if (token === attempt) busy = false
        })
    }
    function visibility() {
      if (document.hidden || !visible) pause()
      else start()
    }
    function preferences() {
      if (!canAuto()) {
        user = false
        pause()
        showFrame(false)
        seek(0)
      } else start()
    }
    function played() {
      if (!visible || manual || document.hidden) {
        pause()
        return
      }
      playingNow(true)
      showFrame(true)
      block(false)
      cancelAnimationFrame(raf)
      loop()
    }
    function paused() {
      playingNow(false)
      cancelAnimationFrame(raf)
      sync()
    }
    const observer = new IntersectionObserver(
      ([e]) => {
        visible = e.isIntersecting && e.intersectionRatio >= 0.1
        if (visible) mount(true)
        visibility()
      },
      { threshold: [0, 0.1] },
    )
    observer.observe(stage.current!)
    video.addEventListener('error', fallback)
    video.addEventListener('playing', played)
    video.addEventListener('pause', paused)
    video.addEventListener('seeked', sync)
    video.addEventListener('timeupdate', sync)
    document.addEventListener('visibilitychange', visibility)
    motion.addEventListener('change', preferences)
    connection?.addEventListener?.('change', preferences)
    action.current = () => {
      if (!video.paused) {
        manual = true
        pause()
      } else {
        visible = true
        user = true
        manual = false
        start()
      }
    }
    return () => {
      disposed = true
      pause()
      observer.disconnect()
      video.removeEventListener('playing', played)
      video.removeEventListener('pause', paused)
      video.removeEventListener('error', fallback)
      video.removeEventListener('seeked', sync)
      video.removeEventListener('timeupdate', sync)
      document.removeEventListener('visibilitychange', visibility)
      motion.removeEventListener('change', preferences)
      connection?.removeEventListener?.('change', preferences)
      video.removeAttribute('src')
      video.load()
    }
  }, [retry])
  const cue = film.cues.find((c) => c.start <= position && c.end > position) ?? film.cues[0]
  return (
    <figure className="showreel" aria-label="Manifold repair">
      <div className="screen" ref={stage}>
        {mounted && !lostPoster && (
          <picture hidden={firstFrame}>
            <source media="(max-width: 700px)" srcSet={asset('media/showreel-mobile.webp')} />
            <img
              width="1920"
              height="1080"
              fetchPriority="high"
              onError={() => losePoster(true)}
              src={asset('media/showreel.webp')}
              alt="Six machined components. An orange ring marks the right port above the eight-blade impeller."
            />
          </picture>
        )}
        {lostPoster && !firstFrame && <p>Six-part preview unavailable. Open Studio for the measurements.</p>}
        <video
          ref={ref}
          preload="none"
          muted
          playsInline
          loop
          aria-label="Silent CAD repair film"
          aria-describedby="caption film-summary"
          data-visible={firstFrame}
          disablePictureInPicture
        />
      </div>
      <figcaption>
        <div className="transport">
          {failed ? (
            <button
              className="play"
              aria-label="Retry film"
              onClick={() => {
                fail(false)
                seek(0)
                again((n) => n + 1)
              }}
            >
              <RotateCcw />
            </button>
          ) : (
            <button
              className="play"
              aria-label={playing ? 'Pause film' : 'Play film'}
              onClick={() => action.current()}
            >
              {playing ? <Pause fill="currentColor" /> : <Play fill="currentColor" />}
            </button>
          )}
          <div className="captionGroup">
            <span id="caption" key={cue.start}>
              {blocked ? 'Press Play to start the film.' : cue.caption}
            </span>
          </div>
          <div className="filmTimeline">
            <span className="filmTime" aria-hidden="true">
              {timecode(position)}
            </span>
            <div className="filmSeek">
              <div className="filmSegments" aria-hidden="true">
                {film.cues.map((c) => (
                  <span key={c.start} style={{ flex: c.end - c.start }}>
                    <i
                      style={{
                        transform:
                          'scaleX(' +
                          Math.max(0, Math.min(1, (position - c.start) / (c.end - c.start))) +
                          ')',
                      }}
                    />
                  </span>
                ))}
              </div>
              <input
                type="range"
                className="filmClock"
                aria-label="Film position"
                aria-valuetext={
                  (position / film.fps).toFixed(1) +
                  ' of ' +
                  film.frames / film.fps +
                  ' seconds. ' +
                  cue.caption
                }
                min={0}
                max={film.frames - 1}
                value={position}
                disabled={!firstFrame}
                onChange={(e) => {
                  if (ref.current) ref.current.currentTime = +e.target.value / film.fps
                }}
              />
            </div>
            <span className="filmTime" aria-hidden="true">
              {timecode(film.frames)}
            </span>
          </div>
        </div>
        <Summary error={failed} />
      </figcaption>
    </figure>
  )
}

export function Hero({ report }: { report: string }) {
  return (
    <section className="hero" aria-labelledby="headline">
      <h1 id="headline">
        <span>The code runs.</span> <span>The port is blocked.</span>
      </h1>
      <p>
        GeoAssert is an AI agent for LLM-generated CAD. It measures the solid, locates the faulty operation
        and verifies each repair.
      </p>
      <div className="actions">
        <a
          className="primary"
          href={location.pathname + primaryLink}
          onClick={(e) => {
            if (!e.metaKey && !e.ctrlKey && !e.shiftKey && e.button === 0) {
              e.preventDefault()
              navigate(primaryLink)
            }
          }}
        >
          Inspect the blocked port <ArrowRight />
        </a>
        <a className="textLink" href={report}>
          Explore the benchmark <ArrowRight />
        </a>
      </div>
      <Showreel />
    </section>
  )
}
