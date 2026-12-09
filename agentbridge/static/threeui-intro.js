/* ThreeUI <TextAnimationCollection variant="threeui-intro" /> for a page without React.

   Source bundle: https://threeui.com/source-code/threeui-intro.json
   Revision 5a736cd3c1f6f19802f61ebb10e1701b9f7aa26e.

   The animation itself is the canonical document, served unmodified from
   vendor/threeui/creator-studio-intro.html (SHA-256 e14795f2...e18cbe). This file is a
   plain-JavaScript port of the wrapper in NeuformIsolatedEffects.tsx: buildFocusedDocument()
   and the sandboxed srcDoc iframe that <NeuformIsolatedEffect> renders. The focus style and
   focus script are the ones that component injects; only the wordmark text and mark differ. */
(function () {
  "use strict";
  var SOURCE_URL = "/static/vendor/threeui/creator-studio-intro.html";
  var DEFAULTS = { mode: "dark", hue: 0, saturation: 1, brightness: 1 };

  /* EFFECTS.threeUIIntro, with the wordmark supplied by the caller */
  function definitionFor(options) {
    return {
      title: options.title || "Chromatic wordmark intro",
      background: "#000000",
      theme: { nativeMode: "dark", lightBackground: "#f4f7fb", darkBackground: "#000000", invertBackground: true },
      targets: [{ selector: "#stage", role: "background" }],
      hiddenTargets: [".sr"],
      introWordmark: {
        sceneSelector: "#comp .scene:first-child",
        text: String(options.text).slice(0, 14),  /* the source scene has fourteen letter slots */
        fontSize: options.fontSize || 130,
        endTime: 1.7,
        holdTime: 1.1,
        logoSvg: options.logoSvg,
      },
    };
  }

  function clamp(value, minimum, maximum) {
    return Math.min(maximum, Math.max(minimum, value));
  }

  function effectBackground(definition, mode) {
    return (definition.theme && definition.theme[mode + "Background"]) || definition.background;
  }

  function buildFocusedDocument(source, definition, mode) {
    const background = effectBackground(definition, mode);
    const invertBackground = definition.theme?.invertBackground === true && definition.theme.nativeMode !== mode;
    const targetJson = JSON.stringify(definition.targets).replace(/</g, "\\u003c");
    const hiddenTargetJson = JSON.stringify(definition.hiddenTargets ?? []).replace(/</g, "\\u003c");
    const introWordmarkJson = JSON.stringify(definition.introWordmark ?? null).replace(/</g, "\\u003c");
    const modeJson = JSON.stringify(mode);
    const backgroundFilter = invertBackground ? "filter: invert(1) hue-rotate(180deg) saturate(.92) brightness(1.02) !important;" : "";
    const introWordmarkStyle = definition.introWordmark
      ? `${definition.introWordmark.sceneSelector} .tx { font-size: ${definition.introWordmark.fontSize}px !important; }`
      : "";
    const focusStyle = `<style data-threeui-focus>
html, body { width: 100% !important; height: 100% !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important; overflow: hidden !important; background: ${background} !important; color-scheme: ${mode} !important; }
body { position: relative !important; display: flex !important; align-items: center !important; justify-content: center !important; }
body > * { visibility: hidden !important; }
body[data-threeui-ready] > [data-threeui-role] { visibility: visible !important; }
[data-threeui-residual] { display: none !important; }
[data-threeui-hidden] { display: none !important; }
[data-threeui-role="background"] { position: fixed !important; inset: 0 !important; width: 100% !important; height: 100% !important; max-width: none !important; max-height: none !important; z-index: 0 !important; opacity: 1 !important; pointer-events: none !important; ${backgroundFilter} }
[data-threeui-role="background"][data-threeui-fit="contain-square"] { position: absolute !important; top: 50% !important; right: auto !important; bottom: auto !important; left: 50% !important; width: min(100vw, 100vh) !important; height: min(100vw, 100vh) !important; aspect-ratio: 1 / 1 !important; transform: translate(-50%, -50%) !important; }
[data-threeui-role="button"] { position: relative !important; z-index: 2 !important; opacity: 1 !important; flex: none !important; }
[data-threeui-role="button"]:not([data-threeui-preserve-transform]) { transform: none !important; }
[data-threeui-role="visual"] { position: relative !important; z-index: 1 !important; width: min(100%, 1040px) !important; max-width: 1040px !important; max-height: 100% !important; margin: auto !important; padding: 24px !important; overflow: auto !important; opacity: 1 !important; filter: none !important; }
[data-threeui-role="visual"]:not([data-threeui-preserve-transform]) { transform: none !important; }
[data-threeui-role="visual"][data-threeui-fit="contain-square"] { flex: none !important; width: min(calc(100vw - 32px), calc(100vh - 32px)) !important; max-width: none !important; height: min(calc(100vw - 32px), calc(100vh - 32px)) !important; max-height: none !important; aspect-ratio: 1 / 1 !important; padding: 0 !important; overflow: hidden !important; }
[data-threeui-role="visual"][data-threeui-fit="wide-wordmark"] { width: min(calc(100vw - 48px), 1180px) !important; max-width: calc(100vw - 48px) !important; height: auto !important; max-height: none !important; aspect-ratio: 16 / 3 !important; padding: 0 !important; overflow: hidden !important; }
[data-threeui-role="visual"][data-threeui-fit="portrait-stage"] { position: absolute !important; top: 50% !important; right: auto !important; bottom: auto !important; left: 50% !important; width: 1080px !important; max-width: none !important; height: 1350px !important; max-height: none !important; padding: 0 !important; overflow: hidden !important; transform-origin: center !important; }
${introWordmarkStyle}
</style>`;
    const focusScript = `<script data-threeui-focus>
(function () {
  document.documentElement.dataset.sfMode = ${modeJson};
  var isolated = false;
  function isolate() {
    if (isolated) return;
    var specs = ${targetJson};
    var hiddenSelectors = ${hiddenTargetJson};
    var introWordmark = ${introWordmarkJson};
    var roots = [];
    hiddenSelectors.forEach(function (selector) {
      document.querySelectorAll(selector).forEach(function (element) {
        element.setAttribute('data-threeui-hidden', '');
        element.setAttribute('aria-hidden', 'true');
        if ('inert' in element) element.inert = true;
      });
    });
    specs.forEach(function (spec) {
      var element = document.querySelector(spec.selector);
      if (!element) return;
      element.setAttribute('data-threeui-role', spec.role);
      if (spec.fit) element.setAttribute('data-threeui-fit', spec.fit);
      if (spec.preserveTransform) element.setAttribute('data-threeui-preserve-transform', '');
      if (!roots.some(function (root) { return root.contains(element); })) roots.push(element);
    });
    if (introWordmark) {
      var introScene = document.querySelector(introWordmark.sceneSelector);
      var introText = introScene && introScene.querySelector('.tx');
      var introMark = introText && introText.querySelector('.mark');
      if (introText && introMark) {
        introMark.innerHTML = introWordmark.logoSvg;
        var introCharacters = Array.from(introText.children).filter(function (element) { return element !== introMark; });
        introCharacters.forEach(function (element, index) {
          element.textContent = introWordmark.text[index] === ' ' ? '\u00a0' : (introWordmark.text[index] || '');
          element.style.display = index < introWordmark.text.length ? 'inline-block' : 'none';
        });
      }
      var introReducedMotion = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      var introStartedAt = performance.now();
      function renderIntroWordmark(now) {
        if (typeof window.__seek !== 'function') return;
        if (introReducedMotion) {
          window.__seek(introWordmark.endTime);
          return;
        }
        var introCycle = introWordmark.endTime + introWordmark.holdTime;
        var introTime = ((now - introStartedAt) / 1000) % introCycle;
        window.__seek(Math.min(introTime, introWordmark.endTime));
        requestAnimationFrame(renderIntroWordmark);
      }
      requestAnimationFrame(renderIntroWordmark);
    }
    if (!roots.length) return;
    isolated = true;
    roots.forEach(function (root) {
      var placeholderLink = root.matches('a[href="#"]') ? root : root.querySelector('a[href="#"]');
      if (placeholderLink) placeholderLink.addEventListener('click', function (event) { event.preventDefault(); });
      document.body.appendChild(root);
    });
    Array.from(document.body.children).forEach(function (element) {
      if (roots.indexOf(element) !== -1) return;
      element.setAttribute('data-threeui-residual', '');
      element.setAttribute('aria-hidden', 'true');
      if ('inert' in element) element.inert = true;
    });
    document.body.setAttribute('data-threeui-ready', '');
    requestAnimationFrame(function () { window.dispatchEvent(new Event('resize')); });
  }
  function scheduleIsolation() { setTimeout(isolate, 100); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', scheduleIsolation, { once: true });
  else scheduleIsolation();
  window.addEventListener('load', isolate, { once: true });
})();
</script>`;
    return source
      .replace(/<\/head>/i, `${focusStyle}</head>`)
      .replace(/<\/body>/i, `${focusScript}</body>`);
  }

  var sourcePromise = null;
  function loadSource() {
    if (!sourcePromise) {
      sourcePromise = fetch(SOURCE_URL).then(function (response) {
        if (!response.ok) throw new Error("ThreeUI intro source: HTTP " + response.status);
        return response.text();
      }).catch(function (error) { sourcePromise = null; throw error; });
    }
    return sourcePromise;
  }

  /* <NeuformIsolatedEffect>: one sandboxed srcDoc iframe that fills its host.
     options: { text, logoSvg, title?, mode?, hue?, saturation?, brightness?, className? } */
  function mount(host, options) {
    var mode = options.mode === "light" ? "light" : "dark";
    var definition = definitionFor(options);
    var hue = clamp(options.hue ?? DEFAULTS.hue, -180, 180);
    var saturation = clamp(options.saturation ?? DEFAULTS.saturation, 0, 2);
    var brightness = clamp(options.brightness ?? DEFAULTS.brightness, 0.35, 1.65);
    var filter = hue === 0 && saturation === 1 && brightness === 1
      ? ""
      : "hue-rotate(" + hue + "deg) saturate(" + saturation + ") brightness(" + brightness + ")";
    var frame = null, cancelled = false;
    loadSource().then(function (source) {
      if (cancelled) return;
      frame = document.createElement("iframe");
      if (options.className) frame.className = options.className;
      frame.dataset.mode = mode;
      frame.title = definition.title;
      frame.setAttribute("sandbox", "allow-scripts");
      frame.setAttribute("loading", "eager");
      frame.style.display = "block";
      frame.style.width = "100%";
      frame.style.height = "100%";
      frame.style.border = "0";
      frame.style.background = effectBackground(definition, mode);
      if (filter) frame.style.filter = filter;
      frame.srcdoc = buildFocusedDocument(source, definition, mode);
      host.appendChild(frame);
    }).catch(function () { host.hidden = true; });
    return function unmount() {
      cancelled = true;
      if (frame) frame.remove();
      frame = null;
    };
  }

  window.ThreeUIIntro = { mount: mount };
})();
