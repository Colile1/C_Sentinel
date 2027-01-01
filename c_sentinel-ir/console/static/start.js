/*
 * start.js - the first screen of the public demo: one attack, investigated in
 * three steps. Each step links to the full screen it came from.
 *
 * Loaded before app.js, whose helpers it uses once the page is running.
 *
 * Author: Colile
 */
'use strict';

const ATTACK_RULE = 'Multiple Failed Logins';

/** Purpose: one step's card. Inputs: number, title, body HTML, and the full
 *  screen's route and link text. Output: HTML. */
function startStep(number, title, body, screen, linkText) {
  return `<section class="card outlined stack start-step">
    <div class="row"><span class="step-number">${number}</span><h2 class="title-large">${esc(title)}</h2></div>
    ${body}
    <div><a class="btn btn-text" href="#/${screen}">${esc(linkText)}${icon('arrow_forward')}</a></div>
  </section>`;
}

/** Purpose: the alert this investigation follows. Inputs: the detection result.
 *  Output: the alert. */
function attackAlert(run) {
  return run.alerts.find((a) => a.ruleName === ATTACK_RULE);
}

/** Purpose: the alerts step. Inputs: the detection result. Output: HTML. */
function startAlerts(run) {
  const rules = [...new Set(run.alerts.map((a) => a.ruleName))];
  const main = attackAlert(run);
  return startStep(1, 'What happened', `
    <p>The four detection rules checked ${run.eventsEvaluated} security events and raised ${run.alertsRaised} alerts:
      ${rules.map((r) => `<b>${esc(r)}</b>`).join(', ')}.</p>
    <div class="banner error">${icon('warning')}<div class="grow">
      <div class="title-small">${esc(main.description)}</div>
      <div class="body-small">${esc(main.recommendedAction)}</div></div>${sevTag(main.severity)}</div>`,
  'alerts', 'See every alert and its evidence');
}

/** Purpose: the graph step. Inputs: the neighbourhood reply. Output: HTML. */
function startGraph(reply) {
  return startStep(2, 'How it connects', reply.ok
    ? `<p>The knowledge graph links the alert to the events behind it, the matching attack technique in
        MITRE ATT&amp;CK, and the controls that reduce it. Read it from left to right.</p>${neighbourhoodSvg(reply.data)}`
    : errorBanner(errorText(reply)), 'graph', 'Explore the graph');
}

/** Purpose: the answer step. Inputs: the question, the reply. Output: HTML. */
function startAnswer(question, reply) {
  if (!reply.ok) return startStep(3, 'What to do about it', errorBanner(errorText(reply)), 'ask', 'Ask a question');
  const { evidence } = reply.data;
  return startStep(3, 'What to do about it', `
    <p class="muted">${esc(question)}</p>
    <div class="answer">${esc(reply.data.text)}</div>
    <div class="row">${answerTags(reply.data)}<span class="body-small muted">Built from ${evidence.nodes.length} graph nodes,
      ${evidence.relationships.length} relationships and ${evidence.documents.length} source documents</span></div>`,
  'ask', 'Ask your own question');
}

/**
 * Purpose: run the investigation. The alerts show as soon as they exist, so a
 *          sleeping graph database never hides them.
 * Inputs:  out - the element the steps are written to.
 * Output:  none.
 */
async function investigate(out) {
  out.innerHTML = '<div class="progress"></div>';
  const run = await api('/console/api/soc/detect', { method: 'POST', body: { source: 'capture' } });
  if (!run.ok) { out.innerHTML = errorBanner(errorText(run)); return; }
  updateAlertBadge();
  const first = startAlerts(run.data);
  out.innerHTML = `${first}<div class="progress"></div>`;

  const alerts = await loadGraphAlerts(true);
  const { alertId } = attackAlert(run.data);
  if (!alerts || !alerts.some((a) => a.alertId === alertId)) {
    out.innerHTML = first + startGraph({ ok: false, data: { message: alerts
      ? 'The knowledge graph does not hold this recording yet, so the last two steps are missing.'
      : 'The knowledge graph is not answering, so the last two steps are missing. Its free database sleeps when nobody uses it. Please try again in a few minutes.' } });
    return;
  }
  const question = `Why was alert ${alertId} created and what should be done?`;
  const [graph, answer] = await Promise.all([
    api(`/console/api/graph/neighbourhood?alertId=${encodeURIComponent(alertId)}`),
    api('/console/api/graph/rag/ask', { method: 'POST', body: { question, use_llm: false } }),
  ]);
  if (!out.isConnected) return;
  out.innerHTML = first + startGraph(graph) + startAnswer(question, answer);
}

/** Purpose: the start screen. Inputs: the content element. Output: none. */
function renderStart(el) {
  el.innerHTML = `
    <div class="start-hero">
      <h2 class="start-title">Somebody is guessing passwords. Can you see who, and what to do about it?</h2>
      <p>Sentinel-IR watches a small incident-reporting system, detects attacks in its security events, and explains each
        alert using a knowledge graph. This recorded attack was made on a test copy, and nothing you do here can break it.</p>
      <button class="btn btn-filled btn-large" id="start-go">${icon('search')}Investigate the attack</button>
      <p class="muted" id="start-status" role="status"></p>
    </div>
    <div id="start-out" class="stack start-steps"></div>`;
  $('#start-go').onclick = async (event) => {
    const button = event.currentTarget;
    const status = $('#start-status');
    button.disabled = true;
    status.textContent = 'Investigating…';
    await investigate($('#start-out'));
    status.textContent = 'Done. Read the steps below.';
    button.disabled = false;
  };
}
