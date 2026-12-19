/* Does the big screen fit? Loaded only with /screen?fitcheck. Once the page has drawn the game and its fonts,
   it lists everything that reaches past the window, or that a box with overflow hidden cuts off, and writes the
   list as JSON into <pre id="fitcheck">, where tests/test_screen_fits.py reads it through headless Chrome.
   Decorations that hang over the edges on purpose (baubles, toasts, the unlock overlay) are left out. */
(function(){
  const SLACK = 1.5;  // px: sub-pixel rounding is not a layout bug
  const DECORATION = '#garland, #unlock, .toast, .thrown, .reveal, .sign .rope, script, style';

  const isShown = el => {
    const style = getComputedStyle(el);
    return style.display !== 'none' && style.visibility !== 'hidden' && Number(style.opacity) > 0;
  };
  const clips = el => {
    const style = getComputedStyle(el);
    return ['hidden', 'clip', 'auto', 'scroll'].includes(style.overflowY) || ['hidden', 'clip', 'auto', 'scroll'].includes(style.overflowX);
  };
  const hasContent = el => el.matches('img, svg, canvas, .face, .door, .pip')
    || [...el.childNodes].some(node => node.nodeType === Node.TEXT_NODE && node.textContent.trim());
  const describe = el => {
    const text = (el.textContent || '').trim().replace(/\s+/g, ' ').slice(0, 40);
    return `${el.tagName.toLowerCase()}${el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\s+/).join('.') : ''}${text ? ` "${text}"` : ''}`;
  };
  const outside = (inner, outer) => inner.top < outer.top - SLACK || inner.left < outer.left - SLACK
    || inner.bottom > outer.bottom + SLACK || inner.right > outer.right + SLACK;

  function whatDoesNotFit(){
    const windowBox = {top: 0, left: 0, bottom: innerHeight, right: innerWidth};
    const problems = [];
    for (const el of document.querySelectorAll('#root *')) {
      if (el.closest(DECORATION) || !isShown(el) || !hasContent(el)) continue;
      const box = el.getBoundingClientRect();
      if (box.width === 0 || box.height === 0) continue;
      if (outside(box, windowBox)) { problems.push(`${describe(el)} reaches past the window`); continue; }
      for (let parent = el.parentElement; parent && parent.id !== 'root'; parent = parent.parentElement) {
        if (clips(parent) && outside(box, parent.getBoundingClientRect())) {
          problems.push(`${describe(el)} is cut off by ${describe(parent).split(' ')[0]}`);
          break;
        }
      }
    }
    return problems;
  }

  const pause = ms => new Promise(resolve => setTimeout(resolve, ms));
  async function theGameIsDrawn(){
    for (let waited = 0; waited < 15000; waited += 100) {
      if (document.querySelector('#root header')) return true;
      await pause(100);
    }
    return false;
  }
  async function report(){
    const drawn = await theGameIsDrawn();
    await document.fonts.ready;
    await pause(1200);   // its pop-in animations
    const problems = drawn ? whatDoesNotFit() : ['the game never reached the page'];
    const result = {width: innerWidth, height: innerHeight, problems};
    const out = document.createElement('pre');
    out.id = 'fitcheck';
    out.textContent = JSON.stringify(result);
    document.body.appendChild(out);
  }
  addEventListener('load', report);
})();
