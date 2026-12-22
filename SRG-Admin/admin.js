"use strict";
const $ = id => document.getElementById(id);
let map, positions, firstFit = true, previous = new Map(), pending = 0, timer;
let alarmSignature = "";
let channelTimer, cameraEpoch=0;
let cameraVehicle = "", cameraList = [], cameraTimer;
function askUpdate(message,confirmLabel="Zleć sprawdzenie") {
  return new Promise(resolve => {
    const box=document.createElement("dialog");
    const text=document.createElement("p");
    text.textContent=message;
    box.append(text);
    for(const [label,value] of [["Anuluj","no"],[confirmLabel,"yes"]]){
      const button=document.createElement("button");
      button.textContent=label;
      button.onclick=()=>box.close(value);
      box.append(button," ");
    }
    box.onclose=()=>{box.remove();resolve(box.returnValue==="yes");};
    document.body.append(box);
    box.showModal();
  });
}
function installationStatus(app) {
  if (!app) return "Brak raportu wersji";
  if (!app.latest) return "Brak danych katalogu";
  if (app.versionCode === app.latest.versionCode) return "Zainstalowano aktualną wersję";
  if (app.versionCode > app.latest.versionCode) return "Wersja nowsza niż w katalogu";
  return "Brak potwierdzenia instalacji " + app.latest.versionName;
}
function commandStatus(info) {
  if (!info?.id) return "Brak zlecenia";
  if (info.received) return "Odebrano " + date(info.received);
  return info.expires * 1000 > Date.now() ? "Oczekuje do " + date(info.expires) : "Wygasło bez odbioru";
}
function updateCaption(info) {
  if (!info?.id) return "Zleć aktualizację";
  if (info.received) return "Sterownik odebrał zlecenie";
  return info.expires * 1000 > Date.now() ? "Aktualizacja zlecona" : "Zleć aktualizację";
}
const date = value => value ? new Date(value * 1000).toLocaleString("pl-PL") : "—";

async function request(path, data) {
  const response = await fetch(path.replace(/^\//, ""), data === undefined ? {} : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  });
  const result = await response.json();
  if (!response.ok) throw Object.assign(new Error(result.error), {status: response.status});
  return result;
}

function showPanel(visible) {
  $("login").hidden = visible;
  $("panel").hidden = $("nav").hidden = !visible;
  if (visible && !map) {
    map = L.map("map").setView([50.052, 21.41], 10);
    L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
      maxZoom: 19, attribution: "© OpenStreetMap contributors"
    }).addTo(map);
    positions = L.layerGroup().addTo(map);
  }
  if (visible) map.invalidateSize();
}

function render(vehicles) {
  positions.clearLayers();
  const points = [];
  $("count").textContent = "(" + vehicles.length + ")";
  $("vehicles").replaceChildren(...vehicles.map(vehicle => {
    const data = vehicle.payload || {};
    const article = document.createElement("article");
    const title = document.createElement("strong");
    title.textContent = vehicle.number + (vehicle.display ? " · " + vehicle.display : "");
    article.append(title);
    const cameras = document.createElement("button");
    cameras.textContent = "Kamery";
    cameras.onclick = () => openCameras(vehicle.number);
    article.append(document.createElement("br"), cameras);
    const update = document.createElement("button");
    update.textContent = updateCaption(vehicle.update);
    update.onclick = async () => {
      try {
        const info = await request("/api/update/" + vehicle.number);
        update.textContent = updateCaption(info);
        if (info.id && !info.received && info.expires * 1000 > Date.now()) {
          $("fleetUpdateStatus").textContent="Pojazd "+vehicle.number+" · oczekiwanie na odbiór do "+date(info.expires);
          return;
        }
        if (!await askUpdate("Zlecić aktualizację poza aktywną kursówką w pojeździe " + vehicle.number + "?")) return;
        const queued = await request("/api/update/" + vehicle.number,{});
        update.textContent = updateCaption(queued);
        $("fleetUpdateStatus").textContent="Pojazd "+vehicle.number+" · zlecono aktualizację. Od SRGMobile 1.5.95 poza kursówką Android 12+ spróbuje zainstalować ją automatycznie. Starszy Android poprosi o zgodę.";
      } catch(error) { $("status").textContent=error.message; }
    };
    article.append(document.createTextNode(" "), update);
    const app = vehicle.appVersion;
    const pilot = vehicle.pilot;
    if(pilot){
      const button = document.createElement("button");
      const supported = app?.package==="pl.srgmobile.testgps" && app.versionCode>=1159700;
      const installed = supported && app.versionCode>=pilot.versionCode;
      const waiting = vehicle.update?.testCode===pilot.versionCode && !vehicle.update.received && vehicle.update.expires*1000>Date.now();
      button.textContent = !supported ? "Test wymaga 1.5.97+" : installed ? "Test już zainstalowany lub nowszy" :
          waiting ? "Test oczekuje" : "Zleć test · "+pilot.versionName;
      button.disabled = !supported || installed || waiting;
      button.onclick = async () => {
        if(!await askUpdate("Zlecić test "+pilot.versionName+" tylko dla pojazdu "+vehicle.number+"? Instalacja poza kursówką. Powrót do zwykłego wydania wymaga wyższego numeru wersji.","Zleć test"))return;
        button.disabled=true;
        try {
          const queued=await request("/api/test-update/"+vehicle.number,{versionCode:pilot.versionCode});
          $("fleetUpdateStatus").textContent="Test "+queued.testName+" · tylko pojazd "+vehicle.number+" · ważny do "+date(queued.expires);
        } catch(error) {button.disabled=false;$("fleetUpdateStatus").textContent=error.message;}
      };
      article.append(document.createTextNode(" "),button);
    }
    const state = vehicle.online ? "Online" : "Offline";
    for (const text of [state,
      "SRGMobile · " + (app ? app.versionName + " · raport " + date(app.seen) : "—"),
      vehicle.update?.testCode && app?.versionCode===vehicle.update.testCode ? "Potwierdzono instalację testu" : installationStatus(app),
      (vehicle.update?.testName ? "Test "+vehicle.update.testName : "Zlecenie")+" · "+commandStatus(vehicle.update),
      ...(vehicle.update?.events || []).map(event => date(event.seen)+" · "+event.message),
      "Zadanie: " + (data.duty ?? "—"), "Kierunek: " + (data.direction || "—"),
      "Przystanek: " + (data.currentStop || "—"), "Następny: " + (data.nextStop || "—"),
      "Odchyłka: " + (data.delay ?? "—"), "Ostatni sygnał: " + date(vehicle.last_seen),
      "GPS: " + date(vehicle.position_seen)]) {
      const line = document.createElement("p");
      line.textContent = text;
      article.append(line);
    }
    const hw=vehicle.hardware;
    const yes=x=>x===true?'tak':x===false?'nie':'—';
    const audio=hw?.audio||{};
    const rows=hw?[
      'Odczyt sprzętu '+date(vehicle.hw_seen),
      'RS-485 · port otwarty '+yes(hw.connected)+' · '+(hw.baud??'—')+' Bd',
      'Odebrano '+(hw.rx??'—')+' B · błędy '+(hw.errors??'—'),
      'Ostatni odbiór '+(hw.lastRx?date(hw.lastRx/1000):'—'),
      'Tablice · automat '+yes(hw.auto)+' · profil '+(hw.profile||'—')+' · adresy '+(hw.addresses||'—'),
      'KRG · monitoring '+yes(hw.monitor)+' · odpowiadają '+(hw.connected&&hw.monitor?(hw.krg||'brak'):'—'),
      'Blokada na sterowniku · '+yes(hw.locked),
      'Wyjścia zewnętrzne · '+(audio.outputs===''?'brak':audio.outputs??'—'),
      'Zapowiedzi · wyjście dozwolone '+yes(audio.allowed)+' · '+(hw.speaker||'—')+' · '+(hw.volume??'—')+'%',
      'Multimedia Android · '+(audio.media??'—')+'/'+(audio.max??'—')
    ]:['Sprzęt · brak aktualnego raportu'];
    for(const text of rows){const line=document.createElement('p');line.textContent=text;article.append(line);}
    if (previous.has(vehicle.number) && previous.get(vehicle.number) !== state) {
      const entry = document.createElement("li");
      entry.textContent = new Date().toLocaleTimeString("pl-PL") + " · " + title.textContent + " · " + state;
      $("events").prepend(entry);
      if ($("events").children.length > 50) $("events").lastChild.remove();
      $("badge").textContent = String(++pending);
    }
    if (Number.isFinite(data.lat) && Number.isFinite(data.lon)) {
      const point = [data.lat, data.lon];
      points.push(point);
      const label = document.createElement("span");
      label.textContent = title.textContent + " · " + state;
      L.circleMarker(point, {radius: 10, color: vehicle.online ? "#005eae" : "#59646b"})
        .addTo(positions).bindTooltip(label, {permanent: true});
      const locate = document.createElement("button");
      locate.textContent = "Pokaż na mapie";
      locate.onclick = () => { map.setView(point, 15); $("map").scrollIntoView(); };
      article.append(locate);
    }
    return article;
  }));
  previous = new Map(vehicles.map(vehicle => [vehicle.number, vehicle.online ? "Online" : "Offline"]));
  if (firstFit && points.length) {
    map.fitBounds(points, {padding: [32, 32], maxZoom: 14});
    firstFit = false;
  }
}

let watchTimer,watchNumber="";
function stopCamera(keep=false) {
  clearInterval(watchTimer);
  if(watchNumber&&!keep){
    request("/api/watch/"+watchNumber,{channel:0}).catch(()=>{});
    watchNumber="";
  }
  clearInterval(cameraTimer);
  $("cameraImage").hidden = true;
  $("cameraImage").removeAttribute("src");
}

const channelButtons=document.createElement("div");
$("cameraSelect").after(channelButtons);
function paintChannels(){
  [...channelButtons.children].forEach((button,index)=>{
    const selected=index===$("cameraSelect").selectedIndex&&!$("cameraImage").hidden;
    button.setAttribute("aria-pressed",String(selected));
    button.style.background=selected?"#fff":"";
  });
}
function playCamera() {
  stopCamera(cameraList[$("cameraSelect").value]?.live);
  const source = cameraList[$("cameraSelect").value];
  if (!source) return;
  $("cameraStatus").textContent = "Łączenie…";
  $("cameraImage").hidden = false;
  paintChannels();
  const image = $("cameraImage");
  if (source.live) {
    const number=watchNumber=cameraVehicle;
    const watch=()=>request("/api/watch/"+number,{channel:Number(source.url.split("/").pop())}).catch(()=>{});
    watch();
    watchTimer=setInterval(watch,3500);
    const update = () => { image.src = source.url + "?t=" + Date.now(); };
    update();
    cameraTimer = setInterval(update, 2200);
  } else image.src = source.url;
}

function setCameras(sources) {
  stopCamera();
  cameraList = sources;
  channelButtons.replaceChildren(...sources.map((source,index)=>{
    const button=document.createElement("button");
    button.textContent=source.name;
    button.style.margin="5px";
    button.onclick=()=>{$("cameraSelect").selectedIndex=index;playCamera();};
    return button;
  }));
  $("cameraSelect").replaceChildren(...sources.map((source, i) => new Option(source.name, i)));
  $("cameraSelect").disabled = $("cameraPlay").disabled = !sources.length;
  $("cameraSources").value = sources.filter(source => !source.live).map(source => source.name + " | " + source.url).join("\n");
  $("cameraStatus").textContent = sources.length ? "Wybierz kamerę i włącz podgląd." : "Brak skonfigurowanych kamer.";
}

async function openCameras(number) {
  cameraVehicle = number;
  cameraEpoch++;
  $("cameraTitle").textContent = "Kamery · pojazd " + number;
  setCameras([]);
  $("cameraDialog").showModal();
  try { await loadCameras(number); }
  catch (error) { $("cameraStatus").textContent = error.message; }
}
async function loadCameras(number) {
  clearTimeout(channelTimer);
  const epoch=++cameraEpoch;
  const [configured, live] = await Promise.all([
    request("/api/cameras/" + number), request("/api/live-cameras/" + number)
  ]);
  function apply(channels,initial=false){
    const sources=[...channels.map(channel=>({live:true,name:"Sterownik · kamera "+channel,
      url:"api/live-cameras/"+number+"/"+channel})),...configured];
    if(!initial&&JSON.stringify(sources)===JSON.stringify(cameraList))return;
    const previous=cameraList[$("cameraSelect").value]?.url;
    const playing=!$("cameraImage").hidden;
    const draft=$("cameraSources").value;
    setCameras(sources);
    if(!initial)$("cameraSources").value=draft;
    const match=sources.findIndex(s=>s.url===previous);
    if(match>=0){
      $("cameraSelect").value=String(match);
      if(playing)playCamera();
    }
    if(!sources.length)$("cameraStatus").textContent="Czekam na obraz. Na sterowniku włącz kamery w ustawieniach Serwer / GPS.";
  }
  const current=()=>epoch===cameraEpoch&&$("cameraDialog").open;
  if(!current())return;
  apply(live,true);
  async function poll(){
    if(!current())return;
    try{
      const channels=await request("/api/live-cameras/"+number);
      if(current())apply(channels);
    }catch(error){if(current())$("cameraStatus").textContent=error.message;}
    if(current())channelTimer=setTimeout(poll,3500);
  }
  channelTimer=setTimeout(poll,3500);
}

async function refresh() {
  clearTimeout(timer);
  try {
    const [vehicles, alerts] = await Promise.all([request("/api/vehicles"), request("/api/alerts")]);
    showPanel(true);
    render(vehicles);
    renderAlerts(alerts);
    $("status").textContent = "";
    timer = setTimeout(refresh, 8000);
  } catch (error) {
    if (error.status === 401) { showPanel(false); return; }
    $("status").textContent = "Odświeżanie nie powiodło się. Dane mogą być nieaktualne. Ponawiam za 8 s. " + error.message;
    timer = setTimeout(refresh, 8000);
  }
}

function renderAlerts(alerts) {
  const active = alerts.filter(alert => !alert.acknowledged);
  const signature = active.map(alert => alert.id).join(",");
  if (signature && signature !== alarmSignature) $("notices").hidden = false;
  alarmSignature = signature;
  $("badge").textContent = active.length ? "ALARM " + active.length : pending || "";
  $("bell").classList.toggle("alarm", active.length > 0);
  $("alerts").replaceChildren(...alerts.map(alert => {
    const entry = document.createElement("li");
    entry.textContent = "Zagrożenie · pojazd " + alert.number + (alert.display ? " · " + alert.display : "") +
      " · " + date(alert.received) + (alert.acknowledged ? " · Potwierdzono" : " ");
    if (!alert.acknowledged) {
      const ack = document.createElement("button");
      ack.textContent = "Potwierdź odbiór";
      ack.onclick = async () => {
        try { await request("/api/alerts/ack", {id: alert.id}); await refresh(); }
        catch (error) { $("status").textContent = error.message; }
      };
      entry.append(ack);
    }
    return entry;
  }));
}

async function readLog() {
  const name = $("logs").value;
  $("logText").textContent = name ? (await request("/api/logs/" + encodeURIComponent(name))).join("\n") : "Brak logów";
}

async function loadLogs() {
  try {
    const current = $("logs").value;
    const names = await request("/api/logs");
    $("logs").replaceChildren(...names.map(name => new Option(name, name)));
    if (names.includes(current)) $("logs").value = current;
    await readLog();
  } catch (error) { $("logText").textContent = error.message; }
}

$("login").onsubmit = async event => {
  event.preventDefault();
  try {
    await request("/api/login", Object.fromEntries(new FormData(event.currentTarget)));
    $("login").reset();
    await refresh();
    await loadLogs();
  } catch (error) { $("status").textContent = error.message; }
};
$("logout").onclick = async () => { await request("/api/logout", {}); location.reload(); };
$("bell").onclick = () => {
  $("notices").hidden = !$("notices").hidden;
  pending = 0;
  if (!alarmSignature) $("badge").textContent = "";
};
$("refreshLogs").onclick = loadLogs;
$("updateAll").onclick = async () => {
  if (!await askUpdate("Zlecić aktualizację wszystkim sterownikom? Od SRGMobile 1.5.95 instalacja poczeka na zakończenie kursówki.")) return;
  const button = $("updateAll");
  button.disabled = true;
  try {
    const queued = await request("/api/update/all", {});
    $("fleetUpdateStatus").textContent = "Zlecenia dla pojazdów: " + queued.count +
      ". Ważne do " + date(queued.expires) + ".";
  } catch (error) {
    $("fleetUpdateStatus").textContent = error.message;
  } finally {
    button.disabled = false;
  }
};
$("logs").onchange = () => readLog().catch(error => { $("logText").textContent = error.message; });
$("closeCamera").onclick = () => $("cameraDialog").close();
$("cameraDialog").onclose = () => {cameraEpoch++;clearTimeout(channelTimer);stopCamera();};
$("cameraPlay").onclick = playCamera;
$("cameraReload").onclick = () => loadCameras(cameraVehicle).catch(error => { $("cameraStatus").textContent=error.message; });
$("cameraSelect").onchange = () => {
  playCamera();
};
$("cameraImage").onload = () => { if (!$("cameraImage").hidden) $("cameraStatus").textContent = ""; };
$("cameraImage").onerror = () => {
  if (!$("cameraImage").hidden) $("cameraStatus").textContent = "Czekam na obraz. Jeżeli się nie pojawi, sprawdź dostępność kamery na sterowniku.";
};
$("cameraConfig").onsubmit = async event => {
  event.preventDefault();
  try {
    const sources = $("cameraSources").value.split("\n").filter(line => line.trim()).map(line => {
      const separator = line.indexOf("|");
      if (separator < 0) throw new Error("Każdy wiersz wymaga nazwy i adresu oddzielonych znakiem |");
      return {name: line.slice(0, separator).trim(), url: line.slice(separator + 1).trim()};
    });
    await request("/api/cameras/" + cameraVehicle, {sources});
    await loadCameras(cameraVehicle);
  } catch (error) { $("cameraStatus").textContent = error.message; }
};
$("account").onsubmit = async event => {
  event.preventDefault();
  try {
    const account = await request("/api/account", Object.fromEntries(new FormData(event.currentTarget)));
    $("account").reset();
    $("accountStatus").textContent = " Zapisano konto " + account.login;
  } catch (error) { $("accountStatus").textContent = " " + error.message; }
};
refresh().then(() => { if (!$("panel").hidden) loadLogs(); });
