# The scan reader

These files read a scanned report in the visitor's browser. They are served
from this site so that reading a scan sends nothing to anyone else, and a
strict policy (`app/security.py`) lets only these files compile WebAssembly.

Each file was taken unchanged from the official npm package below. Every
package's sha512 integrity was checked against the npm registry, and npm's
advisory database listed no known problems for these versions in December 2026.

| File | Package | Licence |
| --- | --- | --- |
| `tesseract.min.js`, `worker.min.js` | [tesseract.js](https://github.com/naptha/tesseract.js) 7.0.0, `dist/` | Apache-2.0, `LICENSE-tesseract.js.md` |
| `tesseract-core-simd-lstm.wasm.js`, `tesseract-core-lstm.wasm.js` | [tesseract.js-core](https://github.com/naptha/tesseract.js-core) 7.0.0 | Apache-2.0, `LICENSE-tesseract.js-core.txt` |
| `eng.traineddata.gz` | [@tesseract.js-data/eng](https://www.npmjs.com/package/@tesseract.js-data/eng) 1.0.0, `4.0.0_best_int/` | Package MIT; model from Tesseract's tessdata, Apache-2.0 |

`*.LICENSE.txt` are the licence notes the minified scripts point to.

The page picks the SIMD core when the browser supports it, which every current
browser does, and falls back to the plain core for older ones. The
relaxed-SIMD core in the same package is left out on purpose.

SHA-256 of each file as shipped:

```
000c27d9cd0def655f77b36c72a389c0ab13793aa31cb4d7aab56d09c0afbc7e  tesseract.min.js
576b7df7e3393e137e51849357c9adb53fe7ac1bb69bfa06cf3d61520f182c6d  worker.min.js
c58b46a4c796c0b8afccf77591d5b875b6896b45d402bbce8caa6f5362447b38  tesseract-core-simd-lstm.wasm.js
eef5f8b2f8e20e150680b20adaec4a60babafee3adbe8a94583c81fee46e8680  tesseract-core-lstm.wasm.js
45b4cb346724ac1774f1c36f42f182b887bcdb28ebe63e6fff90ac41f3fcff91  eng.traineddata.gz
```

To update, download the new package versions, check their integrity, replace
the files, update this table and the hashes, and run the scan benchmark again.
