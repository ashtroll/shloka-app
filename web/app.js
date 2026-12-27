// Shloka web client: a conversation with the guide. Talks to the API in docs/api.md.
// All text is inserted with textContent (never innerHTML): replies and verses are data, not markup.
// The conversation lives only in this page; nothing you write is stored on the server or in the browser
// (the browser keeps only the light/dark theme choice).

const $ = (sel) => document.querySelector(sel);
const composer = $("#composer");
const question = $("#question");
const send = $("#send");
const count = $("#count");
const chat = $("#main");
const thread = $("#thread");
const welcome = $("#welcome");
const sidebar = $("#sidebar");
const backdrop = $("#backdrop");
const menuButton = $("#menu-button");
const dialog = $("#verse-dialog");

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else node.setAttribute(key, value);
  }
  for (const child of children) if (child) node.append(child);
  return node;
}

// --- verse rendering ---

const DEVANAGARI_DIGITS = "०१२३४५६७८९";
const toDevanagari = (s) => s.replace(/\d/g, (d) => DEVANAGARI_DIGITS[d]);
// Verse ids: a scripture prefix and its numbers (BG2.47, KAU1.2.3, VR2.33.5). Short names for links.
const SHORT_NAMES = { BG: "Gita", ISU: "Isha Up.", KEU: "Kena Up.", KAU: "Katha Up.", MUU: "Mundaka Up.", PRU: "Prashna Up.", TAU: "Taittiriya Up.", AIU: "Aitareya Up.", MDU: "Mandukya Up.", CHU: "Chandogya Up.", YS: "Yoga Sutra", VR: "Ramayana", MB: "Mahabharata" };
const ID_SOURCE = `(?:${Object.keys(SHORT_NAMES).sort((a, b) => b.length - a.length).join("|")})\\d{1,3}(?:\\.\\d{1,3}){0,2}`;
const label = (id) => {
  const m = id.match(/^([A-Z]+)(.*)$/);
  return m && SHORT_NAMES[m[1]] ? `${SHORT_NAMES[m[1]]} ${m[2]}` : id;
};
const numbersOf = (verse) => verse.reference ? verse.reference.split(" ").pop() : `${verse.chapter}.${verse.verse}`;

// The source writes dandas as "|" / "||" and ends with "||२-४७||". For display we use
// the proper danda characters and set the closing number as a gold ॥ २.४७ ॥ marker.
function sanskritNode(verse) {
  const body = verse.sanskrit.replace(/\|\|[^|]*\|\|\s*$/, "").replace(/\|\|/g, "॥").replace(/\|/g, "।").trim();
  const number = toDevanagari(numbersOf(verse));
  return el("p", { class: "sanskrit", lang: "sa" }, body + " ", el("span", { class: "marker", text: `॥ ${number} ॥` }));
}

function speakerNode(verse) {
  const ref = verse.reference || `Bhagavad Gita ${verse.chapter}.${verse.verse}`;
  if (!verse.speaker) return el("p", { class: "speaker", text: ref });
  if (verse.speaker === "Krishna") return el("p", { class: "speaker", text: `${ref}, spoken by Krishna` });
  return el("p", {
    class: "speaker other",
    text: `${ref}, spoken by ${verse.speaker}. These are ${verse.speaker}'s words, not Krishna's teaching.`,
  });
}

function translationText(verse) {
  return (verse.translation?.text || "").replace(/^\s*\d+\.\d+\s*/, "");
}

function verseNode(verse, { withNav = false, withLink = true } = {}) {
  const article = el("article", { class: "verse", id: verse.verse_id });
  article.append(speakerNode(verse), sanskritNode(verse),
    el("p", { class: "transliteration", lang: "sa-Latn", text: verse.transliteration.replace(/\|\|[^|]*\|\|\s*$/, "").trim() }));
  if (verse.translation) {
    article.append(
      el("p", { class: "translation", text: translationText(verse) }),
      el("p", { class: "translator", text: `Translation: ${verse.translation.translator}` }),
    );
  } else {
    article.append(el("p", { class: "translator", text: "We don't have an English translation of this verse yet." }));
  }
  if (withNav) {
    const nav = el("nav", { class: "verse-nav", "aria-label": "Neighbouring verses" });
    nav.append(
      verse.previous_verse_id ? el("a", { href: `#/verse/${verse.previous_verse_id}`, text: `Previous: ${label(verse.previous_verse_id)}` }) : el("span"),
      verse.next_verse_id ? el("a", { href: `#/verse/${verse.next_verse_id}`, text: `Next: ${label(verse.next_verse_id)}` }) : el("span"),
    );
    article.append(nav);
  } else if (withLink) {
    article.append(el("p", { class: "translator" }, el("a", { href: `#/verse/${verse.verse_id}`, text: "Read this verse in context" })));
  }
  return article;
}

function verseDetails(verse, open = false) {
  const first = translationText(verse);
  const summary = el("summary", {}, el("span", { class: "ref", text: label(verse.verse_id) }),
    document.createTextNode(first.length > 90 ? first.slice(0, 90) + "…" : first));
  const details = el("details", { class: "verse-details", "data-verse": verse.verse_id }, summary, verseNode(verse));
  details.open = open;
  return details;
}

// Phone numbers in a helpline contact become tap-to-call links.
function contactNode(contact, tag = "dd") {
  const dd = el(tag);
  for (const part of contact.split(/(\d{3}(?: \d{3})+|\d{2}(?: \d{2})+|\d[\d-]*\d)/)) {
    if (/^\d/.test(part)) dd.append(el("a", { href: `tel:${part.replace(/\D/g, "")}`, text: part }));
    else dd.append(document.createTextNode(part));
  }
  return dd;
}

// --- API ---

async function api(path, options) {
  const response = await fetch(path, options).catch(() => {
    throw new Error("I can't reach your guide. Check your connection, then try again.");
  });
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const code = body?.error?.code;
    if (code === "rate_limited") throw new Error("You've sent a lot of messages in a short time. Wait a minute, then try again.");
    if (code === "bad_request") throw new Error(body.error.message);
    if (code === "not_found") throw new Error("That verse doesn't exist. Check the chapter and verse number.");
    throw new Error("Your guide couldn't reply just now. Try again in a moment.");
  }
  return body;
}

// --- conversation state ---
// turns: {role: "user", content} | {role: "guide", view: <API response>} | {role: "error", content}
// historyStart: after a crisis view, later messages start a fresh conversation for the guide.
let turns = [];
let historyStart = 0;
let busy = false;

function historyForApi() {
  const history = [];
  for (const t of turns.slice(historyStart)) {
    if (t.role === "user") history.push({ role: "user", content: t.content });
    else if (t.role === "guide" && t.view.type === "reply" && t.view.reply) history.push({ role: "guide", content: t.view.reply });
  }
  return history.slice(-40);  // the guide reads only the latest messages
}

// --- message rendering ---

function userMessage(text) {
  return el("li", { class: "msg user" }, el("div", { class: "bubble", text }));
}

function guideShell(extraClass = "") {
  const body = el("div", { class: "body" });
  const li = el("li", { class: `msg guide ${extraClass}`.trim() },
    el("span", { class: "avatar", "aria-hidden": "true", lang: "sa", text: "श्" }), body);
  return { li, body };
}

function replyTextNode(text) {
  const box = el("div", { class: "reply-text" });
  for (const para of text.split(/\n\s*\n/)) {
    const p = el("p");
    for (const part of para.split(new RegExp(`(\\[${ID_SOURCE}\\])`))) {
      const m = part.match(new RegExp(`^\\[(${ID_SOURCE})\\]$`));
      p.append(m ? el("a", { href: `#/verse/${m[1]}`, class: "cite", "data-verse": m[1], text: label(m[1]) }) : document.createTextNode(part));
    }
    box.append(p);
  }
  return box;
}

function crisisNode(answer) {
  const dl = el("dl");
  for (const h of answer.helplines) dl.append(el("dt", { text: `${h.region}: ${h.name}` }), contactNode(h.contact));
  // Help comes before the verse: on a phone the numbers must be visible without scrolling.
  const box = el("div", { class: "crisis", role: "alert" },
    el("h2", { text: "You don't have to face this alone" }),
    el("p", { text: answer.message }),
    contactNode(answer.help_message, "p"), dl);
  if (answer.verse) {
    const verse = verseNode(answer.verse, { withLink: false });
    verse.prepend(el("p", { class: "verse-note", text: answer.verse_note }));
    box.append(verse);
  }
  return box;
}

// Possible signs of risk: the helplines, quietly, under the reply.
function supportNode(support) {
  const list = el("ul", { class: "support-lines" });
  for (const h of support.helplines) list.append(el("li", { text: `${h.region}: ` }, contactNode(h.contact, "span")));
  return el("div", { class: "help-note support", role: "note" }, el("p", { text: support.message }), list);
}

// "Did this help?" Sends only yes/no, the verse ids and the topic: never what was said.
function feedbackNode(answer) {
  const box = el("div", { class: "msg-actions", role: "group", "aria-label": "Feedback on this reply" },
    el("p", { text: "Did this help?" }));
  const sendFeedback = async (helpful) => {
    box.replaceChildren(el("p", { role: "status", text: "Thank you. This helps us choose better verses." }));
    try {
      await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          helpful,
          verse_ids: (answer.verses || []).filter((v) => v.cited !== false).map((v) => v.verse_id).slice(0, 10),
          answer_type: answer.type,
          guidance_topic: answer.guidance?.topic ?? null,
        }),
      });
    } catch { /* feedback is optional; never bother the reader with a failure */ }
  };
  const yes = el("button", { type: "button", class: "secondary", text: "Yes" });
  const no = el("button", { type: "button", class: "secondary", text: "Not really" });
  yes.addEventListener("click", () => sendFeedback(true));
  no.addEventListener("click", () => sendFeedback(false));
  box.append(yes, no);
  return box;
}

function guideMessage(answer, { showTopic, showSupport, isLatest }) {
  if (answer.type === "crisis") {
    const { li, body } = guideShell("crisis");
    body.append(crisisNode(answer));
    return li;
  }
  const { li, body } = guideShell();
  if (answer.guidance && showTopic) {
    body.append(el("p", { class: "turn-heading", text: `What the Gita teaches about ${answer.guidance.label}` }));
    if (answer.guidance.help_message) body.append(el("p", { class: "help-note", role: "note", text: answer.guidance.help_message }));
  }
  let shown = answer.verses;
  if (answer.reply_status === "ok") {
    body.append(replyTextNode(answer.reply));
    shown = answer.verses.filter((v) => v.cited);
  } else if (!shown.length) {
    body.append(el("p", { class: "status", text: answer.reply_status === "disabled"
      ? "I couldn't find a verse that speaks closely to this. Could you tell me a little more?"
      : "I couldn't write a good reply to this just now. Could you say it in other words?" }));
  } else if (answer.reply_status === "withheld") {
    body.append(el("p", { class: "status", text: "My reply didn't pass our accuracy checks, so here are the verses I was working from." }));
  } else if (answer.reply_status === "error") {
    body.append(el("p", { class: "status", text: "I couldn't write a reply just now. Here are the verses that fit what you wrote." }));
  } else {
    body.append(el("p", { class: "status", text: "Here are verses that speak to this." }));
  }
  if (showSupport) body.append(supportNode(answer.support));
  if (shown.length) {
    const box = el("div", { class: "turn-verses" });
    shown.forEach((v, i) => box.append(verseDetails(v, answer.reply_status !== "ok" && i === 0)));
    body.append(box);
  }
  if (isLatest) body.append(feedbackNode(answer));
  return li;
}

function thinkingMessage() {
  const { li, body } = guideShell();
  body.append(el("span", { class: "visually-hidden", text: "Your guide is thinking" }),
    el("span", { class: "thinking", "aria-hidden": "true" }, el("span"), el("span"), el("span")));
  return li;
}

function render() {
  const started = turns.length > 0;
  welcome.hidden = started;
  thread.hidden = !started;
  const nodes = [];
  let topic = null;
  const lastGuide = turns.findLastIndex((t) => t.role === "guide");
  const lastSupport = turns.findLastIndex((t) => t.role === "guide" && t.view.support);  // shown once, not under every reply
  turns.forEach((t, i) => {
    if (t.role === "user") { nodes.push(userMessage(t.content)); return; }
    if (t.role === "error") {  // nobody read the message, so it may have been a call for help
      nodes.push(el("li", { class: "msg" }, el("p", { class: "error", role: "alert", text: t.content }),
        contactNode("In danger? Don't wait for this page. Call 112 (India, Ireland), 911 (US, Canada), 999 (UK) or 000 (Australia).", "p")));
      return;
    }
    const current = t.view.guidance?.topic ?? null;
    nodes.push(guideMessage(t.view, {
      showTopic: current !== null && current !== topic, showSupport: i === lastSupport, isLatest: i === lastGuide,
    }));
    if (current) topic = current;
  });
  if (busy) nodes.push(thinkingMessage());
  thread.replaceChildren(...nodes);
  // Start at the beginning of the newest reply: a long one, or the crisis numbers, must not scroll out of view.
  nodes.at(-1)?.scrollIntoView({ block: "start" });
}

async function say(text) {
  if (busy) return;
  turns = turns.filter((t) => t.role !== "error");
  turns.push({ role: "user", content: text });
  busy = true;
  updateComposer();
  render();
  try {
    const answer = await api("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ messages: historyForApi() }),
    });
    turns.push({ role: "guide", view: answer });
    if (answer.type === "crisis") historyStart = turns.length;
  } catch (err) {
    turns.pop();
    turns.push({ role: "error", content: err.message });
    question.value = text;  // give the message back so it can be sent again
  } finally {
    busy = false;
    updateComposer();
    render();
    question.focus();
  }
}

function newConversation() {
  turns = [];
  historyStart = 0;
  question.value = "";
  updateComposer();
  render();
  closeMenu();
  question.focus();
}

// --- composer ---

function updateComposer() {
  question.style.height = "auto";
  question.style.height = `${Math.min(question.scrollHeight, 192)}px`;
  question.style.overflowY = question.scrollHeight > 192 ? "auto" : "hidden";
  const n = question.value.length;
  const max = question.maxLength;
  count.textContent = n > max * 0.8 ? `${n} / ${max}` : "";
  send.disabled = busy || !question.value.trim();
}

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text || busy) return;
  question.value = "";
  updateComposer();
  say(text);
});

question.addEventListener("input", updateComposer);
question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

for (const starter of document.querySelectorAll(".starter")) {
  starter.addEventListener("click", () => say(starter.textContent));
}

// --- sidebar (a drawer on phones) ---

function openMenu() {
  sidebar.classList.add("open");
  backdrop.hidden = false;
  menuButton.setAttribute("aria-expanded", "true");
  sidebar.querySelector("button, a")?.focus();
}
function closeMenu() {
  if (!sidebar.classList.contains("open")) return;
  sidebar.classList.remove("open");
  backdrop.hidden = true;
  menuButton.setAttribute("aria-expanded", "false");
  menuButton.focus();
}
menuButton.addEventListener("click", openMenu);
backdrop.addEventListener("click", closeMenu);
document.addEventListener("keydown", (event) => { if (event.key === "Escape") closeMenu(); });
$("#new-chat").addEventListener("click", newConversation);
$("#new-chat-top").addEventListener("click", newConversation);

// --- verses: a citation opens its verse inside the reply; #/verse/ID opens a dialog ---

thread.addEventListener("click", (event) => {
  const link = event.target.closest("a.cite");
  if (!link) return;
  const details = link.closest(".msg")?.querySelector(`details[data-verse="${link.dataset.verse}"]`);
  if (!details) return;  // not among the shown verses: the link opens the dialog instead
  event.preventDefault();
  details.open = true;
  details.scrollIntoView({ block: "nearest", behavior: "smooth" });
});

async function showVerse(id) {
  const body = $("#verse-dialog-body");
  $("#verse-dialog-title").textContent = label(id);
  body.replaceChildren(el("p", { class: "status", text: "Loading the verse…" }));
  if (!dialog.open) dialog.showModal();
  try {
    body.replaceChildren(verseNode(await api(`/api/verses/${encodeURIComponent(id)}`), { withNav: true }));
  } catch (err) {
    body.replaceChildren(el("p", { class: "error", text: err.message }));
  }
}
$("#verse-close").addEventListener("click", () => dialog.close());
dialog.addEventListener("close", () => {
  if (location.hash.startsWith("#/verse/")) history.replaceState(null, "", location.pathname + location.search);
});

function route() {
  const match = location.hash.match(new RegExp(`^#/verse/(${ID_SOURCE})$`));
  if (match) showVerse(match[1]);
}
window.addEventListener("hashchange", route);

// --- today's verse (on the empty screen) ---

async function loadDaily() {
  try {
    const { verse } = await api("/api/daily");
    $("#daily-verse").replaceChildren(verseNode(verse));
    $("#daily").hidden = false;
  } catch {
    $("#daily").hidden = true;
  }
}

// --- theme: device -> light -> dark -> device. Only this preference is kept in the browser. ---

const THEMES = ["device", "light", "dark"];
function currentTheme() {
  const t = document.documentElement.dataset.theme;
  return t === "light" || t === "dark" ? t : "device";
}
function applyTheme(theme) {
  if (theme === "device") delete document.documentElement.dataset.theme;
  else document.documentElement.dataset.theme = theme;
  try { theme === "device" ? localStorage.removeItem("shloka-theme") : localStorage.setItem("shloka-theme", theme); } catch {}
  $("#theme-label").textContent = `Theme: ${theme}`;
}
$("#theme-toggle").addEventListener("click", () => applyTheme(THEMES[(THEMES.indexOf(currentTheme()) + 1) % THEMES.length]));
$("#theme-label").textContent = `Theme: ${currentTheme()}`;

updateComposer();
loadDaily();
route();
