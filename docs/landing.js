const ICONS = {
  score: '<path d="M12 4v16M4 12h16" stroke="currentColor" stroke-width="2.5" stroke-linecap="round"/>',
  rec: '<circle cx="12" cy="12" r="6" fill="currentColor"/>',
  stream: '<path d="M5 12.55a11 11 0 0 1 14.08 0M8.53 16.11a6 6 0 0 1 6.95 0M12 20h.01" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/><path d="M2 8.82a15 15 0 0 1 20 0" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>',
  cam: '<rect x="3" y="6" width="13" height="12" rx="2" stroke="currentColor" stroke-width="2" fill="none"/><path d="m16 10 5-3v10l-5-3" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  studio: '<rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" stroke-width="2" fill="none"/><path d="M12 4v16" stroke="currentColor" stroke-width="2"/>',
  cut: '<path d="M13 2 3 14h9l-1 8 10-12h-9l1-8Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  scene: '<rect x="3" y="4" width="18" height="12" rx="2" stroke="currentColor" stroke-width="2" fill="none"/><path d="M8 20h8M12 16v4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  mic: '<rect x="9" y="3" width="6" height="11" rx="3" stroke="currentColor" stroke-width="2" fill="none"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  micOff: '<path d="M9 5a3 3 0 0 1 6 0v5M5 11a7 7 0 0 0 11.4 5.4M12 18v3M3 3l18 18" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>',
  speaker: '<path d="M11 5 6 9H3v6h3l5 4V5Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/><path d="M15.5 8.5a5 5 0 0 1 0 7M19 6a9 9 0 0 1 0 12" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>',
  chapter: '<path d="M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  snap: '<path d="M4 8h3l2-3h6l2 3h3a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2Z" stroke="currentColor" stroke-width="2" fill="none"/><circle cx="12" cy="14" r="3" stroke="currentColor" stroke-width="2" fill="none"/>',
  prev: '<path d="M19 20 9 12l10-8v16ZM5 19V5" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  play: '<path d="m7 4 13 8-13 8V4Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  next: '<path d="m5 4 10 8-10 8V4ZM19 5v14" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  python: '<path d="m8 7-5 5 5 5M16 7l5 5-5 5M14 4l-4 16" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  term: '<rect x="3" y="4" width="18" height="16" rx="2" stroke="currentColor" stroke-width="2" fill="none"/><path d="m7 10 3 2-3 2M13 14h4" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  sun: '<circle cx="12" cy="12" r="4" stroke="currentColor" stroke-width="2" fill="none"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" stroke="currentColor" stroke-width="2" stroke-linecap="round"/>',
  moon: '<path d="M20 14.5A8.5 8.5 0 1 1 9.5 4a6.5 6.5 0 0 0 10.5 10.5Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  hook: '<path d="M10 13a5 5 0 0 0 7.5.5l2.5-2.5a5 5 0 0 0-7-7l-1.5 1.5M14 11a5 5 0 0 0-7.5-.5L4 13a5 5 0 0 0 7 7l1.5-1.5" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round"/>',
  spark: '<path d="m12 3 1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4L12 3Z" stroke="currentColor" stroke-width="2" fill="none" stroke-linejoin="round"/>',
  clip: '<rect x="8" y="3" width="8" height="4" rx="1" stroke="currentColor" stroke-width="2" fill="none"/><path d="M16 5h2a2 2 0 0 1 2 2v13a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2h2" stroke="currentColor" stroke-width="2" fill="none"/>',
  globe: '<circle cx="12" cy="12" r="9" stroke="currentColor" stroke-width="2" fill="none"/><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" stroke="currentColor" stroke-width="1.8" fill="none"/>',
  folder: '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" stroke="currentColor" stroke-width="2" fill="none"/>',
  volDown: '<path d="M11 5 6 9H3v6h3l5 4V5ZM16 12h5" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>',
  volUp: '<path d="M11 5 6 9H3v6h3l5 4V5ZM15 12h6M18 9v6" stroke="currentColor" stroke-width="2" fill="none" stroke-linecap="round" stroke-linejoin="round"/>'
};

const $ = selector => document.querySelector(selector);
const red = '#ff6154', mint = '#73eeb2', blue = '#79baff', gold = '#ffce67', lilac = '#c49aff';
const common = [
  ['Back','prev',blue], ['Play','play',mint], ['Next','next',blue],
  ['Vol -','volDown',gold], ['Vol +','volUp',gold]
];
const profiles = {
  Stream: [
    ['Record','rec',red], ['Go live','stream',mint], ['Camera','cam',blue],
    ['Mic','mic',gold], ['Audio','speaker',lilac],
    ['Main','scene',mint], ['Chat','studio',blue], ['BRB','moon',lilac],
    ['Score','score',gold], ['Marker','chapter',red],
    ['Snapshot','snap',blue], ['Terminal','term',mint], ['Script','python',gold],
    ['Vol -','volDown',lilac], ['Vol +','volUp',lilac]
  ],
  Dev: [
    ['Terminal','term',mint], ['Project','folder',gold], ['Script','python',blue],
    ['Build','cut',lilac], ['Tests','play',mint],
    ['Webhook','hook',red], ['Localhost','globe',blue], ['Paste','clip',gold],
    ['Prompt','spark',lilac], ['Snapshot','snap',blue], ...common
  ],
  Media: [
    ...common, ['Mic','mic',gold], ['Audio','speaker',lilac], ['Camera','cam',blue],
    ['Snapshot','snap',mint], ['Record','rec',red],
    ['Browser','globe',blue], ['Music','folder',gold], ['Movies','folder',lilac],
    ['Dim','moon',blue], ['Bright','sun',gold]
  ]
};

const toggles = {Record:'Recording', 'Go live':'Live', Camera:'Cam on', Mic:'Muted', Audio:'Silent', Play:'Pause'};
const active = new Set(['Main']);
const scenes = ['Main','Chat','BRB'];
let score = 0;
let volume = 50;

function updateMeter() {
  const stream = $('.profiles [aria-pressed=true]').textContent === 'Stream';
  $('#meter-label').textContent = stream ? 'SCORE' : 'CPU';
  $('#meter-value').textContent = stream ? String(score) : '24%';
  $('.lcd i').style.setProperty('--level', stream ? Math.min(100, score * 10) + '%' : '24%');
}
let start = null;
const pad = number => String(number).padStart(2,'0');

function tick() {
  const now = new Date();
  $('time').textContent = pad(now.getHours()) + ':' + pad(now.getMinutes());
  $('#date').textContent = now.toLocaleDateString('en-US',{weekday:'short',day:'numeric'}).toUpperCase();
  const seconds = start ? Math.floor((now - start) / 1000) : 0;
  $('#timer').textContent = pad(Math.floor(seconds / 60)) + ':' + pad(seconds % 60);
  $('.lcd em').textContent = active.has('Go live') ? 'LIVE' : start ? 'REC' : 'STANDBY';
}

// The simulator never contacts Studio or executes test commands.
let demoTimer;
function promptTests() {
  clearInterval(demoTimer);
  const keys = $('.keys');
  const focusInside = keys.contains(document.activeElement);
  keys.classList.add('prompt');
  const labels = ['MCP','Which','tests','should','I run?', '', '', '', '', '', 'Fast','Full','','','Dismiss'];
  keys.replaceChildren(...labels.map((label, index) => {
    const tile = document.createElement(index < 10 || !label ? 'span' : 'button');
    tile.textContent = label;
    if (index >= 10 && label) tile.onclick = () => answer(label);
    return tile;
  }));
  $('output').textContent = 'Demo · Choose Fast or Full to run simulated tests.';
  if (focusInside) $('.keys button').focus({preventScroll:true});
}

function answer(choice) {
  const keys = $('.keys');
  function restore(message) {
    const focusInside = keys.contains(document.activeElement);
    selectProfile($('.profiles [aria-pressed=true]'));
    $('output').textContent = 'Demo · ' + message;
    if (focusInside) $('.keys [data-name="Tests"]').focus({preventScroll:true});
  }
  if (choice === 'Dismiss') return restore('Dismissed. No tests ran.');
  const total = choice === 'Fast' ? 12 : 121;
  let step = 0;
  keys.querySelectorAll('button').forEach(button => { button.disabled = true; });
  [...keys.children].forEach((tile, i) => { tile.textContent = ['MCP',choice,'tests','','0%'][i] || ''; });
  $('output').textContent = 'Demo · Running ' + total + ' simulated tests…';
  demoTimer = setInterval(() => {
    if (++step > 10) return restore(total + ' tests passed. Dev keys restored.');
    keys.children[4].textContent = step * 10 + '%';
    keys.children[4 + step].classList.add('done');
  }, choice === 'Fast' ? 150 : 300);
}

function press(name, held = false) {
  if (name === 'Tests') return promptTests();
  let message = name + ' triggered';
  if (name === 'Score') {
    score = held ? 0 : score + 1;
    message = '{{score}} = ' + score + ' / Hold to reset';
    updateMeter();
  } else if (scenes.includes(name)) {
    scenes.forEach(scene => active.delete(scene));
    active.add(name);
    message = 'OBS scene → ' + name;
  } else if (Object.hasOwn(toggles,name)) {
    if (active.has(name)) active.delete(name);
    else active.add(name);
    message = name + ' → ' + (active.has(name) ? toggles[name] : 'reset');
    if (active.has('Record') || active.has('Go live')) start ??= Date.now();
    else start = null;
    tick();
  } else if (name.startsWith('Vol')) {
    volume = Math.max(0, Math.min(100,volume + (name === 'Vol +' ? 5 : -5)));
    message = 'Volume ' + volume + '%';
  } else if (name === 'Dim' || name === 'Bright') {
    $('.keys').style.filter = name === 'Dim' ? 'brightness(.65)' : '';
  }
  $('output').textContent = 'Demo · ' + message;
  updateKeys();
}

function updateKeys() {
  document.querySelectorAll('.keys button').forEach(button => {
    const name = button.dataset.name;
    const on = active.has(name);
    if (Object.hasOwn(toggles,name) || scenes.includes(name)) button.setAttribute('aria-pressed',on);
    const icon = on && name === 'Mic' ? 'micOff' : button.dataset.icon;
    const label = name === 'Score' ? 'Score ' + score : on && toggles[name] || name;
    button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none">' + ICONS[icon] + '</svg>' + label;
  });
}

function selectProfile(tab) {
  clearInterval(demoTimer);
  $('.keys').classList.remove('prompt');
  $('.keys').style.filter = '';
  const profile = tab.textContent;
  document.querySelectorAll('.profiles button').forEach(btn => btn.setAttribute('aria-pressed',btn === tab));
  $('.keys').replaceChildren(...profiles[profile].map(([name,icon,color]) => {
    const button = document.createElement('button');
    button.dataset.name = name;
    button.dataset.icon = icon;
    button.style.setProperty('--color',color);
    let down;
    if (name === 'Score') {
      button.title = 'Tap to add one. Hold for 700 ms to reset.';
      button.onpointerdown = () => { down = performance.now(); };
      button.onpointercancel = button.onblur = () => { down = undefined; };
      button.onkeydown = event => {
        if (event.key === ' ' && !event.repeat) down = performance.now();
      };
    }
    button.onclick = () => {
      press(name, down !== undefined && performance.now() - down >= 700);
      down = undefined;
    };
    return button;
  }));
  updateMeter();
  $('output').textContent = profile === 'Stream' ? 'Tap Score to count. Hold to reset.' : profile === 'Dev' ? 'Tap Tests to try a Live Deck prompt.' : '';
  updateKeys();
}
document.querySelectorAll('.profiles button').forEach(tab => tab.onclick = () => selectProfile(tab));
selectProfile($('.profiles [aria-pressed=true]'));
$('#try-live').onclick = () => {
  selectProfile($('.profiles button:nth-child(2)'));
  promptTests();
  $('.keys button').focus({preventScroll:true});
};
$('#try-score').onclick = () => {
  selectProfile($('.profiles button'));
  $('.keys [data-name="Score"]').focus({ preventScroll: true });
};
tick();
setInterval(tick,1000);

const shots = [
  ['main','Workspace'], ['obs-chapters','OBS chapters'], ['obs-mute','OBS audio'],
  ['python-copilot','Python editor'], ['ai-studio','AI Studio'], ['light-library','Action library']
];
let current = 0;
document.querySelectorAll('.browse button').forEach((button,index) => {
  button.onclick = () => {
    current = (current + (index ? 1 : -1) + shots.length) % shots.length;
    const [file,label] = shots[current];
    $('.browse span').textContent = label;
    $('.preview img').alt = 'AKP153 Studio — ' + label;
    $('.preview').href = $('.preview img').src = 'screenshots/studio-' + file + '.png';
  };
});

$('#copy').onclick = async function () {
  try {
    await navigator.clipboard.writeText($('pre code').textContent);
    this.textContent = 'Copied';
  } catch {
    const range = document.createRange();
    range.selectNodeContents($('pre code'));
    window.getSelection().removeAllRanges();
    window.getSelection().addRange(range);
    this.textContent = 'Press Ctrl+C';
  }
  setTimeout(() => this.textContent = 'Copy',2000);
};

const platforms = [...document.querySelectorAll('.platforms button')];
const commands = $('pre code');
const windowsCommands = commands.textContent;
const unixCommands = [
  ...windowsCommands.split('\n').slice(0, 2),
  'uv sync',
  './start_studio.sh'
].join('\n');

function renderCommands(source) {
  const fragment = document.createDocumentFragment();
  source.split('\n').forEach((line, row) => {
    if (row) fragment.append('\n');
    line.split(' ').forEach((word, column) => {
      if (column) fragment.append(' ');
      const token = document.createElement('span');
      if (!column) token.className = 'command';
      else if (word.startsWith('-')) token.className = 'option';
      else if (word.includes('.') || line.startsWith('cd ')) token.className = 'path';
      else token.className = 'argument';
      token.textContent = word;
      fragment.append(token);
    });
  });
  commands.replaceChildren(fragment);
}

function selectPlatform(selected) {
  platforms.forEach(button => button.setAttribute('aria-pressed', button === selected));
  document.querySelectorAll('.notes > div').forEach((note, i) => {
    note.hidden = platforms[i] !== selected;
  });
  renderCommands(selected === platforms[0] ? windowsCommands : unixCommands);
  commands.parentElement.scrollLeft = 0;
  $('#copy').textContent = 'Copy';
}
platforms.forEach(button => button.onclick = () => selectPlatform(button));
const os = navigator.userAgentData?.platform || navigator.platform;
selectPlatform(platforms[/mac/i.test(os) ? 2 : /linux/i.test(os) ? 1 : 0]);

const launchVideo = $('#launch-video');
const filmStage = launchVideo?.closest('.film-stage');
const filmPlay = filmStage?.querySelector('.film-play');
if (launchVideo && filmStage && filmPlay) {
  let filmStarted = false;
  const syncFilmState = () => {
    const active = !launchVideo.paused && !launchVideo.ended;
    filmStage.classList.toggle('is-playing', active);
    filmPlay.hidden = active || filmStarted;
  };
  filmPlay.onclick = () => {
    launchVideo.muted = false;
    launchVideo.play().catch(() => {});
  };
  launchVideo.addEventListener('play', syncFilmState);
  launchVideo.addEventListener('playing', () => {
    filmStarted = true;
    syncFilmState();
  });
  launchVideo.addEventListener('pause', syncFilmState);
  launchVideo.addEventListener('ended', () => {
    launchVideo.currentTime = 0;
    filmStarted = false;
    syncFilmState();
  });
}

// All links fall back to the latest published release if asset discovery fails.
async function checkRelease() {
  try {
    const response = await fetch('https://api.github.com/repos/hathym/akp153-studio/releases/latest',
      { signal: AbortSignal.timeout(6000) });
    if (!response.ok) return;
    const release = await response.json();
    if (release.draft || release.prerelease || !/^v\d+\.\d+\.\d+$/.test(release.tag_name)) return;
    const assets = new Set(release.assets.filter(a => a.state === 'uploaded' && a.size > 0).map(a => a.name));
    const tag = release.tag_name;
    $('.build-version').textContent = tag;
    document.querySelectorAll('[data-asset]').forEach(link => {
      const file = link.dataset.asset.replace('{version}', tag.slice(1));
      if (!assets.has(file)) return;
      link.href = 'https://github.com/hathym/akp153-studio/releases/download/' + tag + '/' + file;
      link.hidden = false;
    });
  } catch {
    // The release page works without the GitHub API.
  }
}
checkRelease();
