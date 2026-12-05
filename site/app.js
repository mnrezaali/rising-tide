/* The Rising Tide. Static page; all data from data/tide.json and data/world.json.
   Card text is assembled here from a fixed vocabulary. No source titles are used. */
(function () {
  "use strict";

  // ------------------------------------------------------------ headline metric
  // To swap the headline, change HEADLINE to another key in METRICS, or add one.
  var HEADLINE = "gap";
  var METRICS = {
    gap: {
      how: "<b>The headline</b> takes every incident reported in the 12 months before the current date and works out the average time between them: 8,760 hours in a year divided by the number of incidents.",
      render: function (s) {
        if (s.win < 2) return '<span class="lead">Too few incidents reported in the past 12 months to measure a pace</span>';
        var h = 8760 / s.win, txt;
        if (h < 72) txt = fmt(h, h < 10 ? 1 : 0) + (h === 1 ? " hour" : " hours");
        else txt = fmt(h / 24, h / 24 < 10 ? 1 : 0) + " days";
        return 'A new AI incident reported every <span class="num">' + txt + "</span>";
      }
    },
    perWeek: {
      how: "<b>The headline</b> counts incidents reported in the 12 months before the current date and divides by 52.",
      render: function (s) {
        return '<span class="num">' + fmt(s.win / 52, 1) + "</span> AI incidents reported per week";
      }
    }
  };

  var COLORS = { deepfakes: "#ff7d8f", privacy: "#8fb8ff", bias: "#f5c65f", misinfo: "#c49bff", physical: "#ff9e5c", security: "#5fe3c0", other: "#9fb3c2" };
  var PRIN_COLORS = { fairness: "#f5c65f", transparency: "#8fb8ff", privacy: "#c49bff", robustness: "#5fe3c0", accountability: "#ff9e5c" };
  var HARM_TEXT = {
    deepfakes: "AI generated imitations were reportedly used to deceive, exploit or defraud people.",
    privacy: "Personal data or images were reportedly collected, exposed or used without proper consent.",
    bias: "The system reportedly treated some groups of people unfairly.",
    misinfo: "The system reportedly produced or spread false or misleading information.",
    physical: "A failure of the system reportedly put people's physical safety at risk.",
    security: "The system was reportedly attacked, manipulated or used to attack others.",
    other: "The way the system was built or used reportedly caused harm or serious concern."
  };
  var FLAG_TEXT = { death: "Reports link it to at least one death.", arrest: "It is linked to a wrongful arrest.", injury: "Reports describe people being injured.", legal: "It led to legal or regulatory action.", money: "It involved financial losses.", children: "Children or young people were affected." };
  var FLAG_ORDER = ["death", "arrest", "injury", "legal", "money", "children"];
  var THE = { USA: 1, GBR: 1, NLD: 1, PHL: 1, ARE: 1, CZE: 0, _POOL: 0 };

  // Milestones: generic wording, approximate dates, no product or company names.
  var MILESTONES = [
    [1950.5, "A public question is asked: can machines think?"],
    [1957.5, "A machine learns to recognise simple shapes"],
    [1966.0, "A computer holds a simple typed conversation"],
    [1989.5, "Machines learn to read handwritten numbers"],
    [1997.4, "A machine beats the world chess champion"],
    [2011.1, "A computer wins a televised quiz show"],
    [2012.8, "Deep learning takes off in image recognition"],
    [2015.1, "Machines beat humans at image recognition"],
    [2016.2, "AI beats a top human player at Go"],
    [2017.9, "Face swapping videos spread online", "deepfakes"],
    [2018.9, "AI makes realistic faces", "deepfakes"],
    [2019.2, "AI writes convincing paragraphs", "misinfo"],
    [2022.6, "Anyone can make images from words", "deepfakes"],
    [2022.9, "Chatbots reach the public", "misinfo"],
    [2023.2, "Anyone can clone a voice", "deepfakes"],
    [2024.1, "AI makes realistic video", "deepfakes"],
    [2025.0, "AI agents act on their own", "security"]
  ];
  var TURNS = [
    [2012.8, "Deep learning arrives", "Image recognition jumps in accuracy and machine learning moves out of the lab and into everyday products."],
    [2016.2, "Algorithms at scale", "Automated decisions spread into feeds, hiring, policing and credit, and reporting on unfair outcomes grows."],
    [2017.9, "Fakes become easy", "Face swapping and realistic synthetic faces become available to anyone with a laptop."],
    [2022.9, "Chatbots reach the public", "Text and image generators reach hundreds of millions of people within months."],
    [2023.2, "Voices can be cloned", "A few seconds of audio becomes enough to imitate a voice, and impersonation scams follow."],
    [2025.0, "Agents act on their own", "AI systems begin taking actions in software and online services without a person approving each step."]
  ];

  // ------------------------------------------------------------ helpers
  function $(id) { return document.getElementById(id); }
  function fmt(n, d) { return Number(n).toLocaleString("en-GB", { minimumFractionDigits: d || 0, maximumFractionDigits: d || 0 }); }
  function lerp(a, b, t) { return a + (b - a) * t; }
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  var D, W, END, START = 1950, SPLIT_P = 0.3, SPLIT_Y = 2010;
  function p2y(p) { return p < SPLIT_P ? START + (p / SPLIT_P) * (SPLIT_Y - START) : SPLIT_Y + ((p - SPLIT_P) / (1 - SPLIT_P)) * (END - SPLIT_Y); }
  function y2p(y) { return y < SPLIT_Y ? ((y - START) / (SPLIT_Y - START)) * SPLIT_P : SPLIT_P + ((y - SPLIT_Y) / (END - SPLIT_Y)) * (1 - SPLIT_P); }

  var state = { p: 0, playing: false, speed: 1, region: "world", color: "harm", view: null, viewTarget: null, lastMilestone: -1, toastUntil: 0, turnIx: -1 };
  var inc = [], regionSets = {}, harms, countries, centroids;

  Promise.all([fetch("data/tide.json").then(function (r) { return r.json(); }), fetch("data/world.json").then(function (r) { return r.json(); })])
    .then(function (res) { D = res[0]; W = res[1]; init(); })
    .catch(function () { $("headline").innerHTML = '<span class="lead">The data did not load. Please refresh.</span>'; });

  function init() {
    var b = D.built.split("-");
    END = +b[0] + ((+b[1] - 1) + (+b[2] - 1) / 30) / 12;
    harms = D.harms.map(function (h) { return h.id; });
    countries = D.countries;
    centroids = W.centroids;
    var perCountry = {}, asean = {};
    D.asean.forEach(function (k) { asean[k] = 1; });
    D.incidents.forEach(function (r, i) {
      var iso = r[1] >= 0 ? countries[r[1]] : "_POOL";
      var c = centroids[iso] || centroids._POOL;
      var k = perCountry[iso] = (perCountry[iso] || 0) + 1;
      var ang = k * 2.39996323, rad = 0.78 * Math.sqrt(k);
      inc.push({ i: i, t: r[0], iso: iso, harm: r[2], tech: r[3], sector: r[4], flags: r[5], src: r[6], ref: r[7], yearOnly: r[8], prin: r[9],
        x: c.x + Math.cos(ang) * rad, y: c.y + Math.sin(ang) * rad * 0.9, asean: !!asean[iso], mys: iso === "MYS" });
    });
    regionSets.world = inc;
    regionSets.asean = inc.filter(function (d) { return d.asean; });
    regionSets.malaysia = inc.filter(function (d) { return d.mys; });
    state.view = W.views.world.slice(); state.viewTarget = W.views.world.slice();
    drawMap(); buildLegend(); buildTicks(); bind(); setupOpener();
    document.querySelector(".disclaimer-embed").innerHTML = "<h2>Disclaimer</h2>" + $("disclaimerBody").innerHTML;
    $("howHeadline").innerHTML = METRICS[HEADLINE].how;
    var s = D.stats;
    $("built").textContent = "Data prepared " + D.built + ". " + fmt(s.total) + " incidents: " + fmt(s.aiid) + " from the AI Incident Database and " + fmt(s.aiaaic_kept) + " from the AIAAIC Repository after removing " + fmt(s.aiaaic_duplicates) + " likely duplicates. Capability trend from " + fmt(s.capability_models) + " models with a reported training compute.";
    resize(); window.addEventListener("resize", resize);
    state.p = y2p(1950);
    requestAnimationFrame(loop);
  }

  // ------------------------------------------------------------ map
  var mapPathEls = [];
  var GREY = "#3d4a57";
  var HEAT = ["#2c7bb6", "#abd9e9", "#ffffbf", "#fdae61", "#d7191c"];
  function heatColor(rate) {
    var b = D.heatBreaks || [], i = 0;
    while (i < b.length && rate > b[i]) i++;
    return HEAT[Math.min(i, HEAT.length - 1)];
  }
  function fmtRate(r) {
    return r >= 10 ? fmt(r, 1) : fmt(r, 2);
  }
  function countryName(iso) {
    if (iso === "_POOL") return "No single country";
    return (centroids[iso] && centroids[iso].name) || iso;
  }
  function drawMap() {
    var svg = $("map"), ns = "http://www.w3.org/2000/svg", g = document.createElementNS(ns, "g");
    mapPathEls = [];
    W.paths.forEach(function (p) {
      var el = document.createElementNS(ns, "path");
      el.setAttribute("d", p.d); el.setAttribute("data-id", p.id);
      el.style.fill = GREY;
      if (D.asean.indexOf(p.id) >= 0) el.classList.add("as");
      el.addEventListener("mousemove", onCountryMove);
      el.addEventListener("mouseleave", hideTip);
      el.addEventListener("click", onCountryClick);
      g.appendChild(el);
      mapPathEls.push(el);
    });
    svg.appendChild(g);
    svg.setAttribute("preserveAspectRatio", "xMidYMid meet");
  }
  function setViewBox() {
    var v = state.view;
    $("map").setAttribute("viewBox", v.join(" "));
  }
  function mapTransform() {
    // matches preserveAspectRatio xMidYMid meet
    var cw = dots.width / DPR, ch = dots.height / DPR, v = state.view;
    var s = Math.min(cw / v[2], ch / v[3]);
    return { s: s, ox: (cw - v[2] * s) / 2 - v[0] * s, oy: (ch - v[3] * s) / 2 - v[1] * s };
  }

  // ------------------------------------------------------------ canvases
  var wave = $("wave"), wctx = wave.getContext("2d"), dots = $("dots"), dctx = dots.getContext("2d"), spark = $("spark"), sctx = spark.getContext("2d");
  var DPR = Math.min(window.devicePixelRatio || 1, 2);
  function resize() {
    DPR = Math.min(window.devicePixelRatio || 1, 2);
    [wave, dots, spark].forEach(function (c) { var r = c.getBoundingClientRect(); c.width = Math.max(1, r.width * DPR); c.height = Math.max(1, r.height * DPR); });
    drawSpark();
  }

  function capAt(y) {
    var c = D.capability, ix = Math.max(0, Math.min(c.length - 1, Math.floor((y - c[0][0]) / 0.25)));
    var a = c[ix], b = c[Math.min(c.length - 1, ix + 1)], t = b[0] > a[0] ? Math.max(0, Math.min(1, (y - a[0]) / (b[0] - a[0]))) : 0;
    return lerp(a[1], b[1], t);
  }
  var CAPMIN = 1, CAPMAX = 27.5;
  function drawWave(y, now) {
    var w = wave.width, h = wave.height, cap = capAt(y), lvl = (cap - CAPMIN) / (CAPMAX - CAPMIN);
    var top = h * (1 - (0.05 + 0.6 * Math.max(0, lvl)));
    wctx.clearRect(0, 0, w, h);
    for (var layer = 0; layer < 3; layer++) {
      var amp = h * (0.008 + 0.006 * layer) * (0.6 + lvl), off = layer * h * 0.035, speed = 0.00035 + layer * 0.00015;
      var grd = wctx.createLinearGradient(0, top + off - amp, 0, h);
      grd.addColorStop(0, "rgba(" + [70, 170, 200][layer % 3] + "," + [180, 150, 120][layer] + "," + [210, 200, 190][layer] + "," + (0.16 - layer * 0.035) + ")");
      grd.addColorStop(1, "rgba(5,30,50,0.02)");
      wctx.fillStyle = grd; wctx.beginPath(); wctx.moveTo(0, h);
      for (var x = 0; x <= w; x += 8 * DPR) {
        var yy = top + off + Math.sin(x / (w * (0.11 + layer * 0.05)) + now * speed * (layer % 2 ? -1 : 1)) * amp + Math.sin(x / (w * 0.031) + now * 0.0009) * amp * 0.25;
        wctx.lineTo(x, yy);
      }
      wctx.lineTo(w, h); wctx.closePath(); wctx.fill();
      if (layer === 0) { wctx.strokeStyle = "rgba(150,230,245,0.35)"; wctx.lineWidth = 1.2 * DPR; wctx.stroke(); }
    }
    var e = Math.round(cap);
    $("capLabel").innerHTML = "Capability tide: largest AI training run reported so far, about <b>10<sup>" + e + "</sup></b> operations";
  }

  function lower(arr, t) { var lo = 0, hi = arr.length; while (lo < hi) { var m = (lo + hi) >> 1; if (arr[m].t <= t) lo = m + 1; else hi = m; } return lo; }

  function countryCount(iso, y) {
    var n = 0, lim = lower(inc, y);
    for (var i = 0; i < lim; i++) if (inc[i].iso === iso) n++;
    return n;
  }
  function countryKind(iso, n) {
    if (n < 5) return "low";
    if (!D.internet[iso] || !D.internet[iso].users) return "nowb";
    return "rate";
  }
  function countryRate(iso, n) {
    var u = D.internet[iso];
    if (!u || !u.users) return null;
    return n / (u.users / 1e6);
  }
  function updateHeat(y) {
    var lim = lower(inc, y), counts = {}, pool = 0;
    for (var i = 0; i < lim; i++) {
      var iso = inc[i].iso;
      if (iso === "_POOL") pool++;
      else counts[iso] = (counts[iso] || 0) + 1;
    }
    state.poolN = pool;
    for (i = 0; i < mapPathEls.length; i++) {
      var el = mapPathEls[i], id = el.getAttribute("data-id"), n = counts[id] || 0;
      var kind = countryKind(id, n), fill = GREY;
      if (kind === "rate") fill = heatColor(countryRate(id, n));
      if (el.style.fill !== fill) el.style.fill = fill;
      el.dataset.n = String(n);
      el.dataset.kind = kind;
    }
    positionPool(pool);
  }
  function positionPool(pool) {
    var el = $("poolLabel");
    if (state.region !== "world" || !pool) { el.hidden = true; return; }
    var T = mapTransform(), pc = centroids._POOL, wrap = $("mapWrap").getBoundingClientRect();
    el.hidden = false;
    el.textContent = "No single country (" + fmt(pool) + ")";
    el.style.left = (T.ox + pc.x * T.s) + "px";
    el.style.top = (T.oy + (pc.y - 38) * T.s) + "px";
  }
  function tipHtml(iso, n) {
    var name = countryName(iso);
    var kind = countryKind(iso, n);
    var rateLine;
    if (kind === "low") rateLine = "Not enough reports";
    else if (kind === "nowb") rateLine = "No internet-user figures, so a rate is not shown";
    else rateLine = fmtRate(countryRate(iso, n)) + " per million internet users";
    var nLine = n === 1 ? "1 reported incident" : fmt(n) + " reported incidents";
    return '<div class="tip-name">' + name + "</div><div>" + nLine + '</div><div class="tip-rate">' + rateLine + "</div>";
  }
  function onCountryMove(ev) {
    var iso = ev.currentTarget.getAttribute("data-id");
    var n = +(ev.currentTarget.dataset.n || 0);
    var tip = $("mapTip");
    tip.innerHTML = tipHtml(iso, n);
    tip.hidden = false;
    var wrap = $("mapWrap");
    var r = wrap.getBoundingClientRect();
    var x = ev.clientX - r.left + 14, y = ev.clientY - r.top + 14;
    if (x + 220 > r.width) x = ev.clientX - r.left - 230;
    if (y + 80 > r.height) y = ev.clientY - r.top - 70;
    tip.style.left = Math.max(8, x) + "px";
    tip.style.top = Math.max(8, y) + "px";
  }
  function hideTip() { $("mapTip").hidden = true; }
  function onCountryClick(ev) {
    ev.preventDefault();
    setPlaying(false);
    openCountry(ev.currentTarget.getAttribute("data-id"));
  }
  function openCountry(iso) {
    var y = p2y(state.p), list = [];
    var lim = lower(inc, y);
    for (var i = 0; i < lim; i++) if (inc[i].iso === iso) list.push(inc[i]);
    list.reverse();
    var n = list.length;
    $("clTitle").textContent = countryName(iso);
    $("clMeta").textContent = n === 1 ? "1 reported incident up to this date" : fmt(n) + " reported incidents up to this date";
    $("clRate").textContent = (function () {
      var kind = countryKind(iso, n);
      if (kind === "low") return "Not enough reports";
      if (kind === "nowb") return "No internet-user figures, so a rate is not shown";
      return fmtRate(countryRate(iso, n)) + " reported incidents per million internet users";
    }());
    var box = $("clList");
    box.innerHTML = "";
    var cap = Math.min(list.length, 25);
    for (i = 0; i < cap; i++) {
      (function (d) {
        var b = document.createElement("button");
        var yr = Math.floor(d.t);
        var hid = harms[d.harm];
        b.textContent = yr + "  ·  " + D.harms[d.harm].label;
        b.style.borderLeft = "3px solid " + markerColor(d);
        b.onclick = function () { $("clist").hidden = true; openCard(d); };
        box.appendChild(b);
      }(list[i]));
    }
    if (list.length > cap) {
      var more = document.createElement("p");
      more.className = "fine";
      more.textContent = "Showing the " + cap + " most recent of " + fmt(list.length) + ".";
      box.appendChild(more);
    }
    $("card").hidden = true;
    $("turn").hidden = true;
    $("clist").hidden = false;
  }

  function drawSpark() {
    if (!D) return;
    var w = spark.width, h = spark.height, arr = regionSets[state.region];
    sctx.clearRect(0, 0, w, h);
    var bins = {}, mx = 1;
    arr.forEach(function (d) { var k = Math.floor(d.t * 4) / 4; bins[k] = (bins[k] || 0) + 1; });
    for (var k in bins) mx = Math.max(mx, bins[k]);
    var bw = Math.max(1, (w / ((END - SPLIT_Y) * 4)) * (1 - SPLIT_P) * 0.8);
    for (k in bins) {
      var x = y2p(+k + 0.125) * w, bh = (bins[k] / mx) * (h * 0.72);
      sctx.fillStyle = "rgba(127,214,232,.35)"; sctx.fillRect(x - bw / 2, h * 0.75 - bh, bw, bh);
    }
    sctx.strokeStyle = "rgba(170,235,245,.55)"; sctx.lineWidth = 1.2 * DPR; sctx.beginPath();
    for (var i = 0; i <= 300; i++) { var p = i / 300, yv = (capAt(p2y(p)) - CAPMIN) / (CAPMAX - CAPMIN); var yy = h * 0.75 - yv * h * 0.7; if (i) sctx.lineTo(p * w, yy); else sctx.moveTo(p * w, yy); }
    sctx.stroke();
    MILESTONES.forEach(function (m) { sctx.fillStyle = "rgba(220,236,245,.55)"; sctx.fillRect(y2p(m[0]) * w - DPR / 2, h * 0.76, DPR, h * 0.12); });
  }

  function buildTicks() {
    var t = $("ticks"), yrs = [1950, 1970, 1990, 2010, 2015, 2020, 2025];
    yrs.forEach(function (y) { if (y > END) return; var s = document.createElement("span"); s.style.left = (y2p(y) * 100) + "%"; s.textContent = y; t.appendChild(s); });
  }
  function markerColor(d) {
    return state.color === "principle" ? PRIN_COLORS[D.principles[d.prin].id] : COLORS[harms[d.harm]];
  }
  function buildLegend() {
    var l = $("legend");
    l.innerHTML = "";
    var heat = document.createElement("span");
    heat.className = "heat";
    var bar = document.createElement("span");
    bar.className = "heat-bar";
    bar.setAttribute("aria-hidden", "true");
    HEAT.forEach(function (col) { var i = document.createElement("i"); i.style.background = col; bar.appendChild(i); });
    heat.appendChild(document.createTextNode("Fewer reports per internet user"));
    heat.appendChild(bar);
    heat.appendChild(document.createTextNode("More"));
    l.appendChild(heat);
    var grey = document.createElement("span");
    grey.className = "swatch-sq";
    grey.innerHTML = '<i style="background:' + GREY + '"></i>Not enough reports';
    l.appendChild(grey);
    var items = state.color === "principle" ? D.principles.map(function (p) { return { id: p.id, label: p.label, col: PRIN_COLORS[p.id] }; })
      : D.harms.map(function (h) { return { id: h.id, label: h.label, col: COLORS[h.id] }; });
    items.forEach(function (h) { var s = document.createElement("span"); s.innerHTML = '<i style="background:' + h.col + ";color:" + h.col + '"></i>' + h.label; l.appendChild(s); });
  }
  function drawRing(y) {
    var c = $("ring"), ctx = c.getContext("2d"), W = c.width, arr = regionSets[state.region], n = lower(arr, y);
    ctx.clearRect(0, 0, W, W);
    var counts = [0, 0, 0, 0, 0], total = Math.max(1, n);
    for (var i = 0; i < n; i++) counts[arr[i].prin]++;
    var cx = W / 2, cy = W / 2, r = W * 0.42, r0 = W * 0.25, a = -Math.PI / 2;
    D.principles.forEach(function (p, i) {
      var slice = (counts[i] / total) * Math.PI * 2;
      ctx.beginPath(); ctx.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0);
      ctx.arc(cx, cy, r, a, a + slice); ctx.arc(cx, cy, r0, a + slice, a, true); ctx.closePath();
      ctx.fillStyle = PRIN_COLORS[p.id]; ctx.fill();
      a += slice;
    });
  }

  // ------------------------------------------------------------ stats
  function stats(y) {
    var arr = regionSets[state.region], n = lower(arr, y), a = lower(arr, y - 1), b = lower(arr, y - 2);
    var cur = new Array(7).fill(0), prev = new Array(7).fill(0);
    for (var i = a; i < n; i++) cur[arr[i].harm]++;
    for (i = b; i < a; i++) prev[arr[i].harm]++;
    var base = lower(arr, 2016) - lower(arr, 2015);
    var best = -1, bestUp = 2;
    for (i = 0; i < 7; i++) { var up = cur[i] - prev[i]; if (harms[i] !== "other" && up > bestUp) { bestUp = up; best = i; } }
    return { total: n, win: n - a, base: base, rise: best, riseUp: bestUp };
  }
  function renderStats(y) {
    var s = stats(y);
    $("headline").innerHTML = METRICS[HEADLINE].render(s);
    $("sYear").textContent = Math.floor(y);
    $("sCount").textContent = fmt(s.total);
    if (y < 2016) $("sTide").textContent = "Baseline year is 2015";
    else if (s.base < 5) $("sTide").textContent = "Too few cases in 2015 to compare";
    else $("sTide").textContent = fmt(s.win / s.base, 1) + " times the 2015 level";
    $("sRise").innerHTML = s.rise >= 0 ? '<span style="color:' + COLORS[harms[s.rise]] + '">' + D.harms[s.rise].label + "</span>, up " + fmt(s.riseUp) + " on the year before" : "None clear yet";
    drawRing(y);
  }

  // ------------------------------------------------------------ milestones
  function checkMilestones(y, prevY) {
    if (y <= prevY) return;
    for (var i = 0; i < MILESTONES.length; i++) {
      var m = MILESTONES[i];
      if (m[0] > prevY && m[0] <= y) {
        var t = $("toast");
        t.innerHTML = '<span class="y">' + Math.floor(m[0]) + "</span>" + m[1];
        if (m[2]) t.style.borderColor = COLORS[m[2]]; else t.style.borderColor = "";
        t.classList.add("show");
        state.toastUntil = performance.now() + 3800 / Math.sqrt(state.speed);
      }
    }
  }

  // ------------------------------------------------------------ loop
  var last = performance.now(), prevY = 1949.9, dirty = true;
  function loop(now) {
    var dt = Math.min(0.1, (now - last) / 1000); last = now;
    if (state.playing) {
      state.p += dt * state.speed / 60;
      if (state.p >= 1) { state.p = 1; setPlaying(false); }
      $("slider").value = Math.round(state.p * 1000);
      dirty = true;
    }
    // ease view
    var v = state.view, vt = state.viewTarget, moving = false;
    for (var i = 0; i < 4; i++) { var nv = lerp(v[i], vt[i], 0.12); if (Math.abs(nv - vt[i]) > 0.05) moving = true; else nv = vt[i]; v[i] = nv; }
    setViewBox();
    var y = p2y(state.p);
    checkMilestones(y, prevY); prevY = y;
    if (state.toastUntil && now > state.toastUntil) { $("toast").classList.remove("show"); state.toastUntil = 0; }
    drawWave(y, now);
    updateHeat(y);
    if (dirty || moving) { renderStats(y); dirty = false; }
    requestAnimationFrame(loop);
  }

  function setPlaying(on) {
    state.playing = on;
    $("play").innerHTML = on ? "&#10074;&#10074;" : "&#9654;";
    $("play").setAttribute("aria-label", on ? "Pause" : "Play");
  }

  // ------------------------------------------------------------ cards
  function place(iso) {
    if (iso === "_POOL") return "with no single country named";
    var name = (centroids[iso] && centroids[iso].name) || "an unnamed place";
    return "in " + (THE[iso] ? "the " : "") + name;
  }
  function openCard(d) {
    var hid = harms[d.harm], col = COLORS[hid];
    $("cChip").innerHTML = '<i style="background:' + col + '"></i><span style="color:' + col + '">' + D.harms[d.harm].label + "</span>";
    var yr = Math.floor(d.t), mo = Math.floor((d.t - yr) * 12 + 1e-6);
    var dateTxt = d.yearOnly ? String(yr) : MONTHS[Math.min(11, mo)] + " " + yr;
    var where = d.iso === "_POOL" ? "No single country" : centroids[d.iso].name;
    $("cMeta").textContent = dateTxt + "  \u00b7  " + where;
    var sec = d.sector >= 0 ? " in " + D.sectors[d.sector] : "";
    var tech = D.tech[d.tech];
    if (tech === "an AI system" && hid === "deepfakes") tech = "AI generated fake content";
    $("cText").textContent = "A case involving " + tech + sec + ", reported " + place(d.iso) + ". " + HARM_TEXT[hid];
    var prin = D.principles[d.prin];
    $("cPrin").innerHTML = "Principle at stake: <b style='color:" + PRIN_COLORS[prin.id] + "'>" + prin.label + "</b>";
    var out = "";
    for (var i = 0; i < FLAG_ORDER.length; i++) { var bit = D.flags.indexOf(FLAG_ORDER[i]); if (bit >= 0 && (d.flags & (1 << bit))) { out = FLAG_TEXT[FLAG_ORDER[i]]; break; } }
    $("cOutcome").textContent = out; $("cOutcome").hidden = !out;
    var a = $("cSrc");
    if (d.src === 0) { a.href = "https://incidentdatabase.ai/cite/" + d.ref + "/"; a.textContent = "Source: AI Incident Database, incident " + d.ref; }
    else { var id = "AIAAIC" + String(d.ref).padStart(3, "0"); a.href = "https://www.aiaaic.org/aiaaic-repository"; a.textContent = "Source: AIAAIC Repository, record " + id; }
    $("turn").hidden = true;
    $("card").hidden = false;
  }


  function showTurn(ix) {
    state.turnIx = ix;
    var t = TURNS[ix], arr = regionSets[state.region];
    var after = lower(arr, t[0] + 1) - lower(arr, t[0]), before = lower(arr, t[0]) - lower(arr, t[0] - 1);
    state.p = y2p(Math.min(END, t[0] + 1)); $("slider").value = Math.round(state.p * 1000); dirty = true; prevY = p2y(state.p);
    setPlaying(false);
    $("tMeta").textContent = "Turning point " + (ix + 1) + " of " + TURNS.length + "  \u00b7  about " + Math.floor(t[0]);
    $("tTitle").textContent = t[1];
    var region = state.region === "world" ? "worldwide" : state.region === "asean" ? "in ASEAN" : "in Malaysia";
    var change = before > 0 ? (after >= before ? "up from " : "down from ") + fmt(before) + " in the year before" : "with none recorded in the year before";
    var afterTxt = after === 0 ? "no incidents were" : after === 1 ? "1 incident was" : fmt(after) + " incidents were";
    $("tText").textContent = t[2] + " In the 12 months that followed, " + afterTxt + " reported " + region + ", " + change + ".";
    $("card").hidden = true; $("turn").hidden = false;
  }

  // ------------------------------------------------------------ events
  function dismissOpener() {
    $("opener").hidden = true;
    document.body.classList.remove("opener-on");
    try { sessionStorage.setItem("rising-tide-opener", "1"); } catch (e) {}
  }
  function setupOpener() {
    var shown = false;
    try { shown = sessionStorage.getItem("rising-tide-opener") === "1"; } catch (e) {}
    if (location.hash === "#disclaimer" || location.hash === "#feedback") shown = true;
    if (shown) { $("opener").hidden = true; return; }
    document.body.classList.add("opener-on");
    $("openerGo").onclick = dismissOpener;
    document.addEventListener("keydown", function (e) { if (e.key === "Escape" && !$("opener").hidden) dismissOpener(); });
    $("opener").addEventListener("scroll", function () {
      if ($("opener").scrollTop + $("opener").clientHeight >= $("opener").scrollHeight - 12) dismissOpener();
    });
    document.querySelectorAll('a[href="#disclaimer"], a[href="#feedback"]').forEach(function (a) {
      a.addEventListener("click", function () { dismissOpener(); });
    });
  }

  function bind() {
    $("play").onclick = function () { if (state.p >= 1) { state.p = 0; prevY = 1949.9; } setPlaying(!state.playing); };
    $("slider").oninput = function () { state.p = this.value / 1000; dirty = true; };
    document.querySelectorAll(".speed button").forEach(function (b) {
      b.onclick = function () { document.querySelectorAll(".speed button").forEach(function (x) { x.classList.remove("on"); }); b.classList.add("on"); state.speed = +b.dataset.speed; };
    });
    document.querySelectorAll(".colorMode button").forEach(function (b) {
      b.onclick = function () {
        document.querySelectorAll(".colorMode button").forEach(function (x) { x.classList.remove("on"); });
        b.classList.add("on");
        state.color = b.dataset.color;
        buildLegend();
        dirty = true;
      };
    });
    document.querySelectorAll(".region button").forEach(function (b) {
      b.onclick = function () {
        document.querySelectorAll(".region button").forEach(function (x) { x.classList.remove("on"); }); b.classList.add("on");
        state.region = b.dataset.region; state.viewTarget = W.views[state.region].slice();
        document.querySelectorAll("#map path").forEach(function (p) { var id = p.getAttribute("data-id"); p.classList.toggle("hl", state.region === "asean" ? D.asean.indexOf(id) >= 0 : state.region === "malaysia" ? id === "MYS" : false); });
        dirty = true; drawSpark(); $("card").hidden = true; $("clist").hidden = true; hideTip();
        if (!$("turn").hidden && state.turnIx >= 0) showTurn(state.turnIx);
      };
    });
    $("changed").onclick = function () { showTurn((state.turnIx + 1) % TURNS.length); };
    $("tNext").onclick = function () { showTurn((state.turnIx + 1) % TURNS.length); };
    $("turnClose").onclick = function () { $("turn").hidden = true; };
    $("cardClose").onclick = function () { $("card").hidden = true; };
    $("poolLabel").addEventListener("click", function () { setPlaying(false); openCountry("_POOL"); });
    $("clistClose").onclick = function () { $("clist").hidden = true; };
    document.addEventListener("keydown", function (e) {
      if (e.key === " " && e.target.tagName !== "BUTTON" && e.target.tagName !== "INPUT") { e.preventDefault(); $("play").click(); }
      if (e.key === "Escape") { $("card").hidden = true; $("turn").hidden = true; $("clist").hidden = true; hideTip(); }
    });
  }
})();
