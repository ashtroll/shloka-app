// Shloka web client. Talks to the API in docs/api.md. All text is inserted with
// textContent (never innerHTML) because answers and verses are data, not markup.

const $ = (sel) => document.querySelector(sel);
const form = $("#ask-form");
const question = $("#question");
const button = $("#ask-button");
const count = $("#count");
const result = $("#result");
const daily = $("#daily");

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

// The source writes dandas as "|" / "||" and ends with "||२-४७||". For display we use
// the proper danda characters and set the closing number as a gold ॥ २.४७ ॥ marker.
function sanskritNode(verse) {
  const body = verse.sanskrit
    .replace(/\|\|[^|]*\|\|\s*$/, "")
    .replace(/\|\|/g, "॥")
    .replace(/\|/g, "।")
    .trim();
  const number = toDevanagari(`${verse.chapter}.${verse.verse}`);
  return el("p", { class: "sanskrit", lang: "sa" }, body + " ", el("span", { class: "marker", text: `॥ ${number} ॥` }));
}

function transliterationNode(verse) {
  const text = verse.transliteration.replace(/\|\|[^|]*\|\|\s*$/, "").trim();
  return el("p", { class: "transliteration", lang: "sa-Latn" }, text);
}

function speakerNode(verse) {
  const ref = `Bhagavad Gita ${verse.chapter}.${verse.verse}`;
  if (verse.speaker === "Krishna") return el("p", { class: "speaker", text: `${ref}, spoken by Krishna` });
  return el("p", {
    class: "speaker other",
    text: `${ref}, spoken by ${verse.speaker}. These are ${verse.speaker}'s words, not Krishna's teaching.`,
  });
}

function verseNode(verse, { withNav = false, withLink = true } = {}) {
  const article = el("article", { class: "verse", id: verse.verse_id });
  article.append(speakerNode(verse), sanskritNode(verse), transliterationNode(verse));
  if (verse.translation) {
    article.append(
      el("p", { class: "translation", text: verse.translation.text.replace(/^\s*\d+\.\d+\s*/, "") }),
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

const label = (id) => id.replace(/^BG/, "Gita ");

// Turn "[BG2.47]" citations in the explanation into links to the verse above.
function explanationNode(answer) {
  const box = el("section", { class: "explanation", "aria-label": "Explanation" });
  box.append(el("p", { class: "label", text: `${answer.explanation_label}. It can be wrong; the verses are the source.` }));
  for (const para of answer.explanation.split(/\n\s*\n/)) {
    const p = el("p");
    for (const part of para.split(/(\[BG\d+\.\d+\])/)) {
      const m = part.match(/^\[(BG\d+\.\d+)\]$/);
      p.append(m ? el("a", { href: `#${m[1]}`, text: label(m[1]) }) : document.createTextNode(part));
    }
    box.append(p);
  }
  return box;
}

// Phone numbers in a helpline contact become tap-to-call links.
function contactNode(contact) {
  const dd = el("dd");
  for (const part of contact.split(/(\d{3}(?: \d{3})+|\d{2}(?: \d{2})+|\d[\d-]*\d)/)) {
    if (/^\d/.test(part)) dd.append(el("a", { href: `tel:${part.replace(/\D/g, "")}`, text: part }));
    else dd.append(document.createTextNode(part));
  }
  return dd;
}

// --- states ---

function show(...nodes) {
  result.replaceChildren(...nodes);
  result.hidden = false;
  // The crisis view hides today's verse; any other view brings it back.
  if (daily.dataset.loaded) daily.hidden = false;
}

function showAnswer(answer) {
  if (answer.type === "crisis") {
    // Order: care, one fixed verse to hold on to, then how to get help now.
    const dl = el("dl");
    for (const h of answer.helplines) dl.append(el("dt", { text: `${h.region}: ${h.name}` }), contactNode(h.contact));
    const box = el("div", { class: "crisis", role: "alert" },
      el("h2", { text: "You don't have to face this alone" }),
      el("p", { text: answer.message }));
    if (answer.verse) {
      const verse = verseNode(answer.verse, { withLink: false });
      verse.prepend(el("p", { class: "verse-note", text: answer.verse_note }));
      box.append(verse);
    }
    box.append(el("h3", { text: "Talk to someone now" }), el("p", { text: answer.help_message }), dl);
    show(box);
    daily.hidden = true;
    return;
  }
  if (answer.type === "no_match") {
    show(el("p", { class: "status", text: answer.message }));
    return;
  }
  const heading = answer.guidance
    ? `What the Gita teaches about ${answer.guidance.label}`
    : answer.verses.length === 1 ? "A verse that speaks to this" : "Verses that speak to this";
  const nodes = [el("h2", { text: heading })];
  if (answer.guidance?.help_message) nodes.push(el("p", { class: "help-note", role: "note", text: answer.guidance.help_message }));
  for (const v of answer.verses) nodes.push(verseNode(v));
  if (answer.explanation_status === "ok" && answer.explanation) nodes.push(explanationNode(answer));
  else if (answer.explanation_status === "withheld")
    nodes.push(el("p", { class: "status", text: "An explanation was written but didn't pass our accuracy checks, so only the verses are shown." }));
  nodes.push(feedbackNode(answer));
  show(...nodes);
}

// "Did these verses help?" Sends only yes/no, the verse ids and the topic: never the question.
function feedbackNode(answer) {
  const box = el("div", { class: "feedback", role: "group", "aria-labelledby": "feedback-q" },
    el("p", { id: "feedback-q", text: "Did these verses help?" }));
  const send = async (helpful) => {
    box.replaceChildren(el("p", { class: "status", role: "status", text: "Thank you. This helps us choose better verses." }));
    try {
      await fetch("/api/feedback", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          helpful,
          verse_ids: answer.verses.map((v) => v.verse_id),
          answer_type: answer.type,
          guidance_topic: answer.guidance?.topic ?? null,
        }),
      });
    } catch { /* feedback is optional; never bother the reader with a failure */ }
  };
  const yes = el("button", { type: "button", class: "secondary", text: "Yes" });
  const no = el("button", { type: "button", class: "secondary", text: "Not really" });
  yes.addEventListener("click", () => send(true));
  no.addEventListener("click", () => send(false));
  box.append(el("div", { class: "feedback-buttons" }, yes, no));
  return box;
}

function showError(message) {
  show(el("p", { class: "error", role: "alert", text: message }));
}

// --- API ---

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const code = body?.error?.code;
    if (code === "rate_limited") throw new Error("You've asked a lot of questions in a short time. Wait a minute, then ask again.");
    if (code === "bad_request") throw new Error(body.error.message);
    if (code === "not_found") throw new Error("That verse doesn't exist. Check the chapter and verse number.");
    throw new Error("The server couldn't answer. Try again in a moment.");
  }
  return body;
}

async function ask(text) {
  button.disabled = true;
  button.textContent = "Finding verses…";
  show(el("p", { class: "status", text: "Reading the Gita for verses that fit…" }));
  try {
    showAnswer(await api("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: text }),
    }));
  } catch (err) {
    showError(err.message);
  } finally {
    button.disabled = false;
    button.textContent = "Find verses";
  }
}

async function loadDaily() {
  try {
    const { verse } = await api("/api/daily");
    $("#daily-verse").replaceChildren(verseNode(verse));
    daily.dataset.loaded = "1";
    daily.hidden = false;
  } catch {
    daily.hidden = true;
  }
}

async function showVerse(id) {
  try {
    const verse = await api(`/api/verses/${encodeURIComponent(id)}`);
    show(verseNode(verse, { withNav: true }));
    result.scrollIntoView({ block: "start" });
  } catch (err) {
    showError(err.message);
  }
}

// --- events and routing ---

form.addEventListener("submit", (event) => {
  event.preventDefault();
  const text = question.value.trim();
  if (!text) {
    showError("Write a few words about what you're going through, then select Find verses.");
    question.focus();
    return;
  }
  if (location.hash.startsWith("#/verse/")) history.pushState(null, "", "#/");
  ask(text);
});

question.addEventListener("input", () => { count.textContent = `${question.value.length} / 500`; });
question.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) form.requestSubmit();
});

for (const example of document.querySelectorAll(".example")) {
  example.addEventListener("click", () => {
    question.value = example.textContent;
    question.dispatchEvent(new Event("input"));
    form.requestSubmit();
  });
}

function route() {
  const match = location.hash.match(/^#\/verse\/(BG\d+\.\d+)$/);
  if (match) showVerse(match[1]);
  else if (location.hash === "#/" || location.hash === "") { result.hidden = true; }
}

window.addEventListener("hashchange", route);
loadDaily();
route();
