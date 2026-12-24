/* Puts back decimal points that Tesseract folds into a neighbouring digit.

   On a scan, Tesseract often reads "4.5 - 5.5" as "45-55": the dot ends up
   inside the box of the 5 beside it, with full confidence. This looks at the
   picture itself. Between two digits of a number that has no point or comma,
   a dot is put back only if the pixels show one: a small, roundish blob, apart
   from both digits, sitting on their baseline. A comma hangs below the
   baseline and is taller than it is wide, so it never becomes a point.
   Nothing is guessed: no blob, or more than one place it could go, and the
   number is left exactly as read.

   fix(word, read) takes a Tesseract word ({text, bbox, symbols}) and
   read(x, y, w, h), which returns RGBA pixels of the page like getImageData,
   and gives back the word's text. */
(function (root) {
  'use strict';

  var DIGIT = /^\d$/;

  function median(xs) {
    var s = xs.slice().sort(function (a, b) { return a - b; });
    return s[Math.floor(s.length / 2)];
  }

  /* Dark blobs in a region, 8-connected. Transparent pixels, which is what
     getImageData gives outside the page, count as paper. */
  function blobs(px, w, h) {
    var grey = new Uint8Array(w * h), lo = 255, hi = 0, i;
    for (i = 0; i < w * h; i++) {
      var a = px[i * 4 + 3];
      var g = a === 0 ? 255 : Math.round((px[i * 4] + px[i * 4 + 1] + px[i * 4 + 2]) / 3);
      grey[i] = g;
      if (g < lo) lo = g;
      if (g > hi) hi = g;
    }
    if (hi - lo < 60) return [];
    var cut = (lo + hi) / 2, seen = new Uint8Array(w * h), out = [], stack = [];
    for (i = 0; i < w * h; i++) {
      if (seen[i] || grey[i] >= cut) continue;
      var b = {x0: w, y0: h, x1: -1, y1: -1, area: 0};
      seen[i] = 1; stack.push(i);
      while (stack.length) {
        var p = stack.pop(), x = p % w, y = (p - x) / w;
        b.area++;
        if (x < b.x0) b.x0 = x;
        if (x > b.x1) b.x1 = x;
        if (y < b.y0) b.y0 = y;
        if (y > b.y1) b.y1 = y;
        for (var dy = -1; dy <= 1; dy++) {
          for (var dx = -1; dx <= 1; dx++) {
            var nx = x + dx, ny = y + dy, q = ny * w + nx;
            if (nx < 0 || ny < 0 || nx >= w || ny >= h || seen[q] || grey[q] >= cut) continue;
            seen[q] = 1; stack.push(q);
          }
        }
      }
      out.push(b);
    }
    return out;
  }

  /* Index of the digit, within run, that a dot follows, or -1. */
  function findDot(run, word, read) {
    var wordH = word.bbox.y1 - word.bbox.y0, pad = Math.round(wordH * 0.3);
    var x0 = Math.min.apply(null, run.map(function (s) { return s.bbox.x0; })) - 2;
    var x1 = Math.max.apply(null, run.map(function (s) { return s.bbox.x1; })) + 2;
    var y0 = word.bbox.y0 - pad, y1 = word.bbox.y1 + pad;
    var img = read(x0, y0, x1 - x0, y1 - y0);
    var all = blobs(img.data, img.width, img.height);
    var tall = all.filter(function (b) { return b.y1 - b.y0 + 1 >= wordH * 0.5; });
    if (tall.length < run.length) return -1;
    var h = median(tall.map(function (b) { return b.y1 - b.y0 + 1; }));
    var base = median(tall.map(function (b) { return b.y1; }));

    /* Each tall blob belongs to the symbol whose box it overlaps most. */
    var edges = run.map(function () { return {left: Infinity, right: -Infinity}; });
    tall.forEach(function (b) {
      var best = -1, most = 0;
      run.forEach(function (s, k) {
        var o = Math.min(b.x1, s.bbox.x1 - x0) - Math.max(b.x0, s.bbox.x0 - x0);
        if (o > most) { most = o; best = k; }
      });
      if (best >= 0) {
        edges[best].left = Math.min(edges[best].left, b.x0);
        edges[best].right = Math.max(edges[best].right, b.x1);
      }
    });

    var found = [];
    for (var k = 0; k + 1 < run.length; k++) {
      var gapL = edges[k].right, gapR = edges[k + 1].left;
      if (gapL === -Infinity || gapR === Infinity) continue;
      var dots = all.filter(function (b) {
        var bw = b.x1 - b.x0 + 1, bh = b.y1 - b.y0 + 1;
        return b.x0 > gapL && b.x1 < gapR &&
          bw >= h * 0.08 && bw <= h * 0.34 && bh >= h * 0.08 && bh <= h * 0.34 &&
          bw <= bh * 1.7 && bh <= bw * 1.7 && b.area >= Math.max(4, bw * bh * 0.35) &&
          Math.abs(b.y1 - base) <= h * 0.12 && b.y0 >= base - h * 0.36;
      });
      if (dots.length === 1) found.push(k);
      else if (dots.length > 1) return -1;
    }
    return found.length === 1 ? found[0] : -1;
  }

  function fix(word, read) {
    var syms = word.symbols;
    if (!syms || !syms.length || !word.bbox) return word.text;
    if (syms.map(function (s) { return s.text; }).join('') !== word.text) return word.text;
    var after = {};
    for (var i = 0; i < syms.length;) {
      if (!DIGIT.test(syms[i].text) && syms[i].text !== '.' && syms[i].text !== ',') { i++; continue; }
      var j = i;
      while (j < syms.length && (DIGIT.test(syms[j].text) || syms[j].text === '.' || syms[j].text === ',')) j++;
      var run = syms.slice(i, j);
      if (run.length >= 2 && run.every(function (s) { return DIGIT.test(s.text); })) {
        var k = findDot(run, word, read);
        if (k >= 0) after[i + k] = true;
      }
      i = j;
    }
    return syms.map(function (s, n) { return s.text + (after[n] ? '.' : ''); }).join('');
  }

  root.LabbyDots = {fix: fix};
  if (typeof module === 'object' && module.exports) module.exports = root.LabbyDots;
})(typeof window !== 'undefined' ? window : globalThis);
