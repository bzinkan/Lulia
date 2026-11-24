'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { reportShareProfile } from './browserProfile.mjs';
import { captureSurfaceAllowed } from './reportEvidence.mjs';
import { captureSampler, createReportOcr } from './reportOcr.mjs';

const SCAN_INTERVAL = 460;
const MAX_SCANS = 72;
const MAX_SESSION_TIME = 12 * 60 * 1000;

const unsupported = 'This browser could not share a report. Use a desktop browser that offers tab or window sharing.';
const denied = 'Sharing did not start. Check your browser or school device permissions and try again.';
const wholeScreen = 'Choose a report tab or a separate report window. Lulia cannot read an entire screen.';
const surfaceUnavailable = 'This browser or sharing option is unavailable for the current pilot. Try a supported desktop browser.';

function stopStream(stream) {
  stream?.getTracks().forEach((track) => track.stop());
}

export function useReportCapture(classId, approvedSurfaces) {
  const sessionRef = useRef(null);
  const requestRef = useRef(0);
  const videoRef = useRef(null);
  const [phase, setPhase] = useState('idle');
  const [error, setError] = useState('');
  const [canForward, setCanForward] = useState(false);

  const dispose = useCallback(() => {
    requestRef.current += 1;
    const session = sessionRef.current;
    sessionRef.current = null;
    if (session) {
      session.reading = false;
      clearTimeout(session.timer);
      clearTimeout(session.expiry);
      session.sampler?.getContext('2d')?.clearRect(0, 0, session.sampler.width, session.sampler.height);
      session.cancelRead?.();
      if (session.reader) void session.reader.dispose();
      stopStream(session.stream);
    }
    if (videoRef.current) videoRef.current.srcObject = null;
  }, []);

  useEffect(() => {
    setPhase('idle');
    setError('');
    setCanForward(false);
    return dispose;
  }, [classId, dispose]);

  const stop = useCallback((message = '') => {
    dispose();
    setPhase('stopped');
    setCanForward(false);
    setError(message);
  }, [dispose]);

  const start = useCallback(async () => {
    if (!navigator.mediaDevices?.getDisplayMedia) {
      setError(unsupported);
      return;
    }
    const offered = ['browser', 'window'].filter((surface) => approvedSurfaces.includes(reportShareProfile(navigator, surface)));
    if (!offered.length) {
      setError(surfaceUnavailable);
      return;
    }
    dispose();
    const request = requestRef.current;
    setError('');
    setPhase('requesting');
    const CaptureController = window.CaptureController;
    const controller = typeof CaptureController === 'function' ? new CaptureController() : null;
    let stream;
    try {
      stream = await navigator.mediaDevices.getDisplayMedia({
        video: { displaySurface: offered[0] },
        audio: false,
        selfBrowserSurface: 'exclude',
        monitorTypeSurfaces: 'exclude',
        surfaceSwitching: 'exclude',
        ...(controller ? { controller } : {}),
      });
    } catch (failure) {
      if (request === requestRef.current) {
        setPhase('idle');
        setError(failure?.name === 'NotSupportedError' ? unsupported : denied);
      }
      return;
    }
    if (request !== requestRef.current) {
      stopStream(stream);
      return;
    }
    const track = stream.getVideoTracks()[0];
    const surface = track?.getSettings?.().displaySurface;
    if (!captureSurfaceAllowed(surface) || stream.getAudioTracks().length || track.readyState !== 'live') {
      stopStream(stream);
      setPhase('idle');
      setError(wholeScreen);
      return;
    }
    if (!offered.includes(surface)) {
      stopStream(stream);
      setPhase('idle');
      setError(surfaceUnavailable);
      return;
    }
    if (surface === 'browser') {
      try {
        controller?.setFocusBehavior?.('no-focus-change');
      } catch {
        // Sharing works without changing the browser's focus behavior.
      }
    }
    const session = {
      stream,
      track,
      controller,
      surface,
      reader: null,
      sampler: document.createElement('canvas'),
      reading: false,
      scans: 0,
    };
    sessionRef.current = session;
    track.addEventListener('ended', () => {
      if (sessionRef.current === session) stop('The browser stopped sharing. You can review the rows already read.');
    }, { once: true });
    session.expiry = setTimeout(() => {
      if (sessionRef.current === session) stop('The report sharing session ended. You can review the rows already read.');
    }, MAX_SESSION_TIME);
    if (videoRef.current) videoRef.current.srcObject = stream;
    setCanForward(surface === 'browser' && typeof controller?.forwardWheel === 'function');
    setPhase('preview');
  }, [approvedSurfaces, dispose, stop]);

  const attachPreview = useCallback((video) => {
    videoRef.current = video;
    if (video) video.srcObject = sessionRef.current?.stream ?? null;
  }, []);

  const forwardWheel = useCallback(async () => {
    const session = sessionRef.current;
    if (!session || !videoRef.current || session.surface !== 'browser') return;
    try {
      await session.controller?.forwardWheel?.(videoRef.current);
      if (sessionRef.current === session) setCanForward(false);
    } catch {
      if (sessionRef.current === session) {
        setError('Preview scrolling is unavailable. You can scroll in the shared report instead.');
      }
    }
  }, []);

  const read = useCallback(async (onFrame) => {
    const session = sessionRef.current;
    if (!session || session.reading) return;
    session.reading = true;
    setError('');
    setPhase('reading');
    if (!session.reader) {
      try {
        session.reader = createReportOcr();
        await session.reader.ready;
      } catch {
        if (sessionRef.current === session) stop('Lulia could not start its local report reader.');
        return;
      }
      if (sessionRef.current !== session) return;
    }
    let observedHash = null;
    let readHash = null;
    const tick = async () => {
      if (!session.reading || sessionRef.current !== session) return;
      if (session.track.getSettings().displaySurface !== session.surface) {
        stop(wholeScreen);
        return;
      }
      const video = videoRef.current;
      const hash = video ? captureSampler(video, session.sampler) : null;
      if (hash !== null && hash === observedHash && hash !== readHash) {
        readHash = hash;
        session.scans += 1;
        try {
          const cancellation = new Promise((resolve) => { session.cancelRead = () => resolve(null); });
          const tokens = await Promise.race([session.reader.read(video), cancellation]);
          session.cancelRead = null;
          if (sessionRef.current !== session || tokens === null) return;
          if (onFrame(tokens, readHash) === false) {
            session.reading = false;
            setPhase('preview');
            return;
          }
          if (session.scans >= MAX_SCANS) {
            stop('The reading limit for this session was reached. Review the rows already read.');
            return;
          }
        } catch {
          if (sessionRef.current === session) stop('This report was hard to read. Try again with a larger report window.');
          return;
        }
      }
      observedHash = hash;
      session.timer = setTimeout(tick, SCAN_INTERVAL);
    };
    session.timer = setTimeout(tick, SCAN_INTERVAL);
  }, [stop]);

  return { phase, error, canForward, start, stop, read, forwardWheel, attachPreview };
}
