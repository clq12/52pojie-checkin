/*
 * 52pojie 创宇盾（WZWS）WAF 挑战签名 JS —— getData()
 * 来源：Quicker 分享动作「吾爱破解自动签到」(DaveBoy) 同款算法；
 *       对照公开实现 lolove1/222「吾爱破解论坛签到.py」（yaohuo28507）。
 * 用法：由 Python 侧拼装 var LZ='...',LJ='...',LE='...'; 前缀后调用 getData()。
 *
 * 注意：以下是浏览器指纹固定值，如站点升级挑战算法需同步更新。
 */
function fp_info_generate(e) {
    var a = { errors: {} };
    for (var i in e) {
        var r = e[i], t = r.key, n = r.value;
        if ("string" == typeof n && -1 != n.indexOf("Error: ")) a.errors[t] = n;
        else a[t] = n;
    }
    var o = new Date();
    return a.dateTime = { timestamp: o.getTime() },
        a.fp = "bd5db91d97ce71f00bf0b3eb63790c74",
        a.protocol = "https",
        setVerify(a),
        a;
}
function setVerify(e) {
    var a = e.dateTime.timestamp % 10 || 10;
    for (var i in e) {
        var r = e[i];
        if ("object" == typeof r) {
            var t = 0;
            for (var n in r) {
                var o = r[n];
                if ("number" == typeof o) t += parseInt(o);
                else if ("string" == typeof o) t += o.length;
                else t += a;
            }
            t && (e[i].verify = t * a);
        }
    }
}
function anwser_gernerate() {
    for (var e = 0, a = 1, i = 0; i < LZ.length; i++) {
        e = 2 * (e + LZ.charCodeAt(i));
        a = 2 * (a + i + 1);
    }
    e *= LJ;
    return "WZWS_CONFIRM_PREFIX_LABEL" + (e += a);
}
function encodebody(e) {
    e = JSON.stringify(e);
    var a, i, r, t, n, o, f = LE;
    for (r = e.length, i = 0, a = ""; i < r;) {
        if (t = 255 & e.charCodeAt(i++), i == r) {
            a += f.charAt(t >> 2);
            a += f.charAt((3 & t) << 4);
            a += "==";
            break;
        }
        if (n = e.charCodeAt(i++), i == r) {
            a += f.charAt(t >> 2);
            a += f.charAt((3 & t) << 4 | (240 & n) >> 4);
            a += f.charAt((15 & n) << 2);
            a += "=";
            break;
        }
        o = e.charCodeAt(i++);
        a += f.charAt(t >> 2);
        a += f.charAt((3 & t) << 4 | (240 & n) >> 4);
        a += f.charAt((15 & n) << 2 | (192 & o) >> 6);
        a += f.charAt(63 & o);
    }
    return a;
}
function getData() {
    return encodebody(encodeData);
}
encodeData = {
    fp_infos: fp_info_generate(b = [
        { key: "plugins", value: {
            details: [
                { name: "PDF Viewer", description: "Portable Document Format", filename: "internal-pdf-viewer", mimetypes: [{ type: "application/pdf", suffixes: "pdf" }, { type: "text/pdf", suffixes: "pdf" }] },
                { name: "Chrome PDF Viewer", description: "Portable Document Format", filename: "internal-pdf-viewer", mimetypes: [{ type: "application/pdf", suffixes: "pdf" }, { type: "text/pdf", suffixes: "pdf" }] },
                { name: "Chromium PDF Viewer", description: "Portable Document Format", filename: "internal-pdf-viewer", mimetypes: [{ type: "application/pdf", suffixes: "pdf" }, { type: "text/pdf", suffixes: "pdf" }] },
                { name: "Microsoft Edge PDF Viewer", description: "Portable Document Format", filename: "internal-pdf-viewer", mimetypes: [{ type: "application/pdf", suffixes: "pdf" }, { type: "text/pdf", suffixes: "pdf" }] },
                { name: "WebKit built-in PDF", description: "Portable Document Format", filename: "internal-pdf-viewer", mimetypes: [{ type: "application/pdf", suffixes: "pdf" }, { type: "text/pdf", suffixes: "pdf" }] }
            ],
            names: ["Chrome PDF Viewer", "Chromium PDF Viewer", "Microsoft Edge PDF Viewer", "PDF Viewer", "WebKit built-in PDF"],
            fp: "9772d5556d57fcc8177f76029bfd92ef"
        } },
        { key: "fonts", value: {
            names: ["Arial", "Arial Black", "Arial Narrow", "Calibri", "Cambria", "Cambria Math", "Comic Sans MS", "Consolas", "Courier", "Courier New", "Georgia", "Helvetica", "Impact", "Lucida Console", "Lucida Sans Unicode", "Microsoft Sans Serif", "MS Gothic", "MS PGothic", "MS Sans Serif", "MS Serif", "Palatino Linotype", "Segoe Print", "Segoe Script", "Segoe UI", "Segoe UI Light", "Segoe UI Semibold", "Segoe UI Symbol", "Tahoma", "Times", "Times New Roman", "Trebuchet MS", "Verdana", "Wingdings"],
            fp: "f730c0cc627b3b3d7db9f459836db692"
        } },
        { key: "screenObject", value: {
            screenResolution: [1920, 1080], availableScreenResolution: [1920, 1050], colorDepth: 24,
            isExtended: void 0, availTop: 0, availLeft: 0, pixelDepth: 24, top: 0, left: 0,
            orientation: { angle: 0, type: "landscape-primary" }
        } },
        { key: "intlObject", value: {
            locale: "zh-Hans-CN", calendar: "gregory", numberingSystem: "latn", timeZone: "Asia/Shanghai",
            year: "numeric", month: "numeric", day: "numeric", timezoneOffset: -480
        } },
        { key: "touchSupport", value: [0, !1, !1] },
        { key: "audio", value: "35.749968223273754" },
        { key: "webdriver", value: !1 },
        { key: "webGL", value: {
            webgl_version: "WebGL 1.0",
            webgl_vendor_and_renderer: "Google Inc. (Intel)~ANGLE (Intel, Intel(R) HD Graphics Direct3D11 vs_5_0 ps_5_0), or similar",
            webgl_unmasked_renderer: "ANGLE (Intel, Intel(R) HD Graphics Direct3D11 vs_5_0 ps_5_0), or similar",
            webgl_unmasked_vendor: "Google Inc. (Intel)",
            webgl_aliased_point_size_range: [1, 1024],
            webgl_fragment_shader_medium_int_precision_rangeMax: 30,
            webgl_fragment_shader_medium_int_precision_rangeMin: 31,
            fp: "9631a557b3fdf1c28cfbd6500ad35bc8"
        } },
        { key: "canvas", value: { canvas_winding: !0, fp: "da766c3ea7221c96d06cf280d3a4e60a" } },
        { key: "deviceInfos", value: { deviceMemory: void 0, hardwareConcurrency: 8 } },
        { key: "storageObject", value: { localStorage: !0, openDatabase: !1, indexedDb: !0, sessionStorage: !0, addBehavior: !1 } },
        { key: "navigatorObject", value: {
            userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:123.0) Gecko/20100101 Firefox/123.0",
            platform: "Win32", vendor: "", language: "zh-CN",
            languages: ["zh-CN", "zh", "zh-TW", "zh-HK", "en-US", "en"],
            productSub: "20100101", oscpu: "Windows NT 10.0; Win64; x64"
        } },
        { key: "functions", value: { eval_tostring_length: 37 } }
    ]),
    answer: anwser_gernerate(),
    hostname: "www.52pojie.cn",
    scheme: "https"
};
