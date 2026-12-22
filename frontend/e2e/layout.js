// Layout checks run inside the page. .app-root hides horizontal overflow, so the page never
// scrolls sideways even when something is cut off; these checks measure the elements instead.

/** Problems in the shared header: overlapping or clipped parts, or parts outside the header. */
async function headerProblems(page) {
  return page.evaluate(() => {
    const header = document.querySelector(".site-header");
    const shown = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
    const parts = [...header.children].filter(shown);
    const hr = header.getBoundingClientRect();
    const problems = [];
    const name = (el) => el.className.split(" ")[0];
    parts.forEach((el, i) => {
      const r = el.getBoundingClientRect();
      if (r.left < hr.left - 1 || r.right > hr.right + 1) problems.push(`${name(el)} is outside the header`);
      if (el.scrollWidth > el.clientWidth + 1) problems.push(`${name(el)} content is clipped (${el.scrollWidth} > ${el.clientWidth})`);
      parts.slice(i + 1).forEach((other) => {
        const o = other.getBoundingClientRect();
        const x = Math.min(r.right, o.right) - Math.max(r.left, o.left);
        const y = Math.min(r.bottom, o.bottom) - Math.max(r.top, o.top);
        if (x > 1 && y > 1) problems.push(`${name(el)} overlaps ${name(other)}`);
      });
    });
    header.querySelectorAll(".studio-switch-btn, .theme-switch-btn").forEach((btn) => {
      if (btn.scrollWidth > btn.clientWidth + 1) problems.push(`"${btn.textContent || btn.getAttribute("aria-label")}" is clipped`);
    });
    return problems;
  });
}

/**
 * Visible elements of the active studio that reach past the viewport edge. Content inside an
 * element that scrolls or clips it on purpose (the writing mode bar, the button sheen) is
 * ignored; that element itself is still checked.
 */
async function offscreenElements(page) {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const insideScroller = (el) => {
      for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
        if (p.classList.contains("app-root")) return false;
        if (getComputedStyle(p).overflowX !== "visible") return true;
      }
      return false;
    };
    const found = [];
    document.querySelectorAll(".shell *").forEach((el) => {
      if (!el.getClientRects().length || el.closest("[hidden]")) return;
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.height === 0) return;
      if ((r.right > width + 1 || r.left < -1) && !insideScroller(el)) {
        found.push(`${el.tagName.toLowerCase()}.${String(el.className).split(" ")[0]} [${Math.round(r.left)}, ${Math.round(r.right)}]`);
      }
    });
    return found.slice(0, 10);
  });
}

module.exports = { headerProblems, offscreenElements };
