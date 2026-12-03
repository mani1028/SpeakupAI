import {applyResult, localDate, newId, readProgress, saveCorrection, setSettings, skillLabel, updateProgress} from './progress.js';
import {createPlayer, setupMic} from './voice.js';

const byId = id => document.getElementById(id);
const audioStatus = document.querySelector('[data-audio-status]');
const player = audioStatus ? createPlayer(audioStatus) : null;
const dashboard = document.querySelector('[data-dashboard]');
const lesson = document.querySelector('[data-lesson]');

if (dashboard) setupDashboard();
if (lesson) setupLesson(lesson.dataset.lesson);
window.addEventListener('pagehide', () => player?.stop());

function practiceUrl(mode, reviewId) {
    const path = '/practice/' + encodeURIComponent(mode);
    return reviewId ? path + '?review=' + encodeURIComponent(reviewId) : path;
}

function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
}

async function post(path, data) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 12000);
    try {
        const response = await fetch(path, {
            method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify(data), signal: controller.signal,
        });
        const result = await response.json();
        if (!response.ok) throw new Error(result.error || 'Please try again.');
        return result;
    } catch (error) {
        if (error.name === 'AbortError') throw new Error('That took too long. Please try again.');
        if (error instanceof SyntaxError || error instanceof TypeError) {
            throw new Error('Could not connect. Check your connection and try again.');
        }
        throw error;
    } finally {
        clearTimeout(timer);
    }
}

function setupDashboard() {
    const lessonCards = JSON.parse(byId('lesson-cards').textContent);
    const form = byId('settings-form');
    const closeDailyDialogs = setupDailyDialogs();

    function showView() {
        closeDailyDialogs();
        const views = [...document.querySelectorAll('[data-view]')];
        const current = views.find(view => '#' + view.id === location.hash) || views[0];
        views.forEach(view => { view.hidden = view !== current; });
        document.querySelectorAll('.tabs a, .settings-link').forEach(link => {
            if (link.hash === '#' + current.id) link.setAttribute('aria-current', 'page');
            else link.removeAttribute('aria-current');
        });
        renderDashboard(lessonCards);
        if (current.id === 'settings') {
            const settings = readProgress().settings;
            form.elements.goal.value = settings.goal;
            form.elements.level.value = settings.level;
            form.elements.language.value = settings.language;
            form.elements.slowAudio.checked = settings.slowAudio;
        }
    }

    form.addEventListener('submit', event => {
        event.preventDefault();
        byId('settings-status').textContent = setSettings(form)
            ? 'Settings saved.' : 'Browser storage is unavailable. Settings are temporary.';
    });
    byId('practice-filter').addEventListener('change', event => {
        document.querySelectorAll('[data-group]').forEach(card => {
            card.hidden = Boolean(event.target.value && event.target.value !== card.dataset.group);
        });
    });
    window.addEventListener('hashchange', () => {
        showView();
        const visibleView = document.querySelector('[data-view]:not([hidden])');
        const heading = visibleView.querySelector('h1');
        heading.tabIndex = -1;
        heading.focus();
    });
    window.addEventListener('pageshow', showView);
    window.addEventListener('pagehide', closeDailyDialogs);
    showView();
}

function setupDailyDialogs() {
    const dialogs = Array.from(document.querySelectorAll('.daily-dialog'));
    document.querySelectorAll('[data-dialog]').forEach(button => {
        button.addEventListener('click', () => {
            const dialog = byId(button.dataset.dialog);
            if (!dialog.open) dialog.showModal();
        });
    });
    for (const dialog of dialogs) {
        const dialogPlayer = createPlayer(dialog.querySelector('[data-dialog-audio]'));
        dialog.addEventListener('close', dialogPlayer.stop);
        dialog.addEventListener('click', event => {
            if (event.target === dialog) dialog.close();
        });
        for (const button of dialog.querySelectorAll('[data-play]')) {
            button.addEventListener('click', () => {
                const {play, slow} = button.dataset;
                dialogPlayer.play(button, play, 'English', slow === undefined
                    ? readProgress().settings.slowAudio : slow === 'true');
            });
        }
        if (dialog.id === 'daily-twister-dialog') setupTwisterGenerator(dialog, dialogPlayer);
    }
    return () => {
        for (const dialog of dialogs) {
            if (dialog.open) dialog.close();
        }
    };
}

function setupTwisterGenerator(dialog, dialogPlayer) {
    const button = byId('another-twister');
    const label = byId('daily-twister-label');
    const title = byId('daily-twister-title');
    const hint = byId('daily-twister-hint');
    const status = byId('twister-status');
    const audioButtons = dialog.querySelectorAll('[data-play]');
    const {level, variant: initialVariant} = dialog.dataset;
    const initial = {label: label.textContent, prompt: title.textContent, hint: hint.textContent};
    let variant = initialVariant;
    let request;

    function show(line, heading) {
        dialogPlayer.stop();
        label.textContent = heading;
        title.textContent = line.prompt;
        hint.textContent = line.hint;
        for (const audioButton of audioButtons) audioButton.dataset.play = line.prompt;
    }

    button.addEventListener('click', async () => {
        const controller = new AbortController();
        request = controller;
        button.disabled = true;
        status.textContent = 'Finding another twister…';
        const timeout = setTimeout(() => controller.abort(), 6000);
        try {
            const query = new URLSearchParams({level, variant});
            const response = await fetch('/api/tongue-twister?' + query, {signal: controller.signal});
            if (!response.ok) throw new Error('Could not load a twister');
            const line = await response.json();
            if (request !== controller || !dialog.open) return;
            variant = line.next_variant;
            show(line, 'Tongue twister practice · ' + level[0].toUpperCase() + level.slice(1));
            status.textContent = '';
        } catch {
            if (request === controller && dialog.open) {
                status.textContent = 'Could not load another twister. Try again.';
            }
        } finally {
            clearTimeout(timeout);
            if (request === controller) {
                request = null;
                button.disabled = false;
            }
        }
    });

    dialog.addEventListener('close', () => {
        request?.abort();
        request = null;
        variant = initialVariant;
        status.textContent = '';
        button.disabled = false;
        show(initial, initial.label);
    });
}

function renderDashboard(cards) {
    const data = readProgress();
    const lessonHistory = Object.values(data.lessons);
    const reviews = Object.values(data.reviews).sort((a, b) => a.due.localeCompare(b.due));
    const due = reviews.filter(review => review.due <= localDate());
    const session = Object.values(data.sessions)
        .filter(active => !active.review && active.level === data.settings.level)
        .sort((a, b) => b.updated - a.updated)[0];
    const preferredGroup = data.settings.goal === 'Everyday English' ? 'Daily life' : data.settings.goal;
    const preferred = cards.filter(card => card.group === preferredGroup);
    const recommended = preferred.find(card => !lessonHistory.some(history =>
        history.mode === card.mode && history.level === data.settings.level)) || preferred[0] || cards[0];
    const resume = session && cards.find(card => card.mode === session.mode);

    if (resume) {
        setNext(resume.title, resume.description, practiceUrl(resume.mode), 'Continue practice');
    } else if (due.length) {
        const review = due[0];
        setNext(skillLabel(review.skill), 'Try a fresh example to practice this skill again.',
            practiceUrl(review.target.mode, review.target.id), 'Start review');
    } else {
        setNext(recommended.title, recommended.description, practiceUrl(recommended.mode), 'Start practice');
    }

    byId('lessons-count').textContent = lessonHistory.length;
    byId('days-count').textContent = Object.keys(data.days).length;
    byId('review-count').textContent = due.length;
    renderReviews(byId('today-reviews'), due, 'No exercises due today.');
    renderReviews(byId('all-reviews'), reviews, 'Review exercises will appear after you practice.');
    const corrections = Object.values(data.corrections);
    const saved = byId('saved-corrections');
    saved.replaceChildren();
    if (!corrections.length) saved.append(element('p', 'Save a correction from a lesson to see it here.', 'muted'));
    for (const correction of corrections) {
        const card = element('article', null, 'card correction-card');
        card.append(element('h3', skillLabel(correction.skill)), element('blockquote', correction.example), element('p', correction.reason));
        saved.append(card);
    }
    const suggestion = byId('level-suggestion');
    suggestion.hidden = data.settings.level === 'advanced' || Object.keys(data.independent[data.settings.level] || {}).length < 3;
    if (!suggestion.hidden) suggestion.textContent = 'You’ve answered several exercises independently. Try a higher level in Settings when you’re ready.';
}

function setNext(title, description, href, text) {
    byId('next-title').textContent = title;
    byId('next-description').textContent = description;
    const link = byId('next-link');
    link.href = href;
    const arrow = element('span', '→');
    arrow.setAttribute('aria-hidden', 'true');
    link.replaceChildren(text + ' ', arrow);
}

function renderReviews(container, reviews, emptyMessage) {
    container.replaceChildren();
    if (!reviews.length) container.append(element('p', emptyMessage, 'muted'));
    for (const item of reviews) {
        const wrapper = element('article', null, 'card review-card');
        const details = element('div');
        const dueDate = new Date(item.due + 'T12:00:00');
        const dueLabel = item.due <= localDate() ? 'Ready now' : dueDate.toLocaleDateString(undefined, {month: 'short', day: 'numeric'});
        details.append(element('h3', skillLabel(item.skill)), element('p', dueLabel, 'muted'));
        const link = element('a', 'Review', 'button small');
        link.href = practiceUrl(item.target.mode, item.target.id);
        link.setAttribute('aria-label', 'Review ' + skillLabel(item.skill));
        wrapper.append(details, link);
        container.append(wrapper);
    }
}

function setupLesson(mode) {
    const settings = readProgress().settings;
    const reviewId = new URLSearchParams(location.search).get('review');
    const key = [mode, settings.level, reviewId || 'lesson'].join(':');
    const answer = byId('answer');
    const form = byId('answer-form');
    const send = byId('send');
    const feedback = byId('feedback');
    const status = byId('answer-status');
    let session, tasks, task, result, firstMiss;
    let busy = false;
    let assisted = false;
    let answering = false;
    let retries = 0;
    let history = [];
    let attemptId;
    let audioPlayed = false;
    let repetitions = 0;
    const examplePlayer = createPlayer(byId('example-audio-status'));
    const stopMic = setupMic(byId('mic'), answer, status, () => {
        player.stop();
        examplePlayer.stop();
    });
    const resetTimer = setupTalkTimer();

    async function load() {
        byId('lesson-status').textContent = 'Loading your lesson…';
        byId('reload-lesson').hidden = true;
        try {
            const data = await post('/api/start', {
                mode, level: settings.level, native_lang: settings.language,
                ...(reviewId ? {review_task_id: reviewId} : {}),
            });
            tasks = data.tasks;
            const saved = readProgress().sessions[key];
            session = saved && tasks[saved.index]?.id === saved.taskId ? saved : {
                id: newId(), index: 0, taskId: tasks[0].id, results: [], mode,
                level: settings.level, review: Boolean(reviewId),
            };
            byId('lesson-status').textContent = '';
            byId('step-top').hidden = false;
            byId('exercise').hidden = false;
            if (reviewId) byId('lesson-context').textContent = 'Skill review';
            renderTask(false);
        } catch (error) {
            byId('lesson-status').textContent = error.message;
            byId('reload-lesson').hidden = false;
        }
    }

    function persist(data) {
        data.sessions[key] = {...session, updated: Date.now()};
    }

    function renderTask(focus) {
        task = tasks[session.index];
        attemptId = newId();
        result = null;
        firstMiss = null;
        retries = 0;
        assisted = false;
        audioPlayed = false;
        answering = true;
        player.stop();
        examplePlayer.stop();
        stopMic();
        resetTimer();
        if (!updateProgress(persist)) byId('lesson-status').textContent = 'Browser storage is unavailable. Progress is temporary.';
        byId('step-label').textContent = 'Exercise ' + (session.index + 1) + ' of ' + tasks.length;
        byId('step-progress').max = tasks.length;
        byId('step-progress').value = session.index + 1;
        byId('prompt').textContent = task.prompt;
        const source = byId('source-text');
        source.textContent = task.source || '';
        source.hidden = !task.source;
        source.lang = ({Telugu: 'te', Hindi: 'hi', Tamil: 'ta', Spanish: 'es', French: 'fr'})[task.source_language] || 'en';
        byId('play-prompt').textContent = task.twister ? 'Listen at normal speed' : task.audio ? 'Play clip' : 'Listen to prompt';
        byId('play-slow').hidden = !task.twister;
        byId('show-script').hidden = !task.audio;
        byId('audio-script').textContent = task.audio || '';
        byId('hint').textContent = task.hint;
        for (const name of ['hint', 'script']) {
            byId(name === 'hint' ? 'hint' : 'audio-script').hidden = true;
            const button = byId('show-' + name);
            button.setAttribute('aria-expanded', 'false');
            button.textContent = name === 'hint' ? 'Show hint' : 'Read transcript';
        }
        answer.value = '';
        status.textContent = '';
        byId('self-check').hidden = true;
        byId('save-status').textContent = '';
        feedback.hidden = true;
        form.hidden = Boolean(task.twister);
        byId('repeat-practice').hidden = !task.twister;
        if (task.twister) resetRepetitions();
        if (focus) byId('prompt').focus();
    }

    function toggleSupport(name, targetId, showText, hideText) {
        const button = byId(name);
        button.addEventListener('click', () => {
            const target = byId(targetId);
            target.hidden = !target.hidden;
            button.textContent = target.hidden ? showText : hideText;
            button.setAttribute('aria-expanded', String(!target.hidden));
            assisted ||= !target.hidden;
        });
    }

    byId('play-prompt').addEventListener('click', event => {
        stopMic();
        examplePlayer.stop();
        audioPlayed ||= Boolean(task.audio);
        player.play(event.currentTarget, task.audio || task.source || task.prompt, task.source_language, !task.twister && settings.slowAudio);
    });
    byId('play-slow').addEventListener('click', event => {
        examplePlayer.stop();
        player.play(event.currentTarget, task.prompt, 'English', true);
    });
    byId('play-example').addEventListener('click', event => {
        player.stop();
        examplePlayer.play(event.currentTarget, result.example, 'English', settings.slowAudio);
    });
    toggleSupport('show-hint', 'hint', 'Show hint', 'Hide hint');
    toggleSupport('show-script', 'audio-script', 'Read transcript', 'Hide transcript');
    byId('reload-lesson').addEventListener('click', load);

    function resetRepetitions() {
        repetitions = 0;
        byId('repeat-status').textContent = '0 of 3 repetitions';
    }

    byId('count-repeat').addEventListener('click', () => {
        if (!task.twister || !answering) return;
        repetitions++;
        if (repetitions < 3) {
            byId('repeat-status').textContent = repetitions + ' of 3 repetitions';
            return;
        }
        showFeedback({...task.sample, status: 'practice', outcome: 'practiced'});
    });

    form.addEventListener('submit', async event => {
        event.preventDefault();
        if (busy || !answering) return;
        const text = answer.value.trim();
        if (!text) {
            status.textContent = 'Enter an answer to continue.';
            answer.focus();
            return;
        }
        busy = true;
        stopMic();
        resetTimer();
        byId('self-check').hidden = true;
        send.disabled = true;
        byId('mic').disabled = true;
        answer.readOnly = true;
        status.textContent = 'Checking your answer…';
        try {
            const response = await post('/api/analyze', {
                mode, level: settings.level, native_lang: settings.language, task_id: task.id,
                attempt_id: attemptId, text, history,
            });
            showFeedback(response);
            if (response.status === 'assessed') {
                history = [...history, {role: 'user', content: text}, {role: 'assistant', content: response.reason}].slice(-4);
            }
        } catch (error) {
            status.textContent = error.message;
            byId('self-check').hidden = false;
        } finally {
            busy = false;
            send.disabled = false;
            byId('mic').disabled = false;
            answer.readOnly = false;
        }
    });

    function showFeedback(response) {
        result = response;
        if (result.outcome === 'retry') firstMiss ||= result;
        byId('feedback-title').textContent = {
            correct: 'That works', retry: 'One thing to try', off_topic: 'Try the exercise',
            compare: 'Compare with an example', practiced: 'Three repetitions complete',
        }[result.outcome];
        byId('example').textContent = result.example;
        byId('reason').textContent = result.status === 'self_check'
            ? result.reason + ' This is a sample answer for self-check.' : result.reason;
        const note = byId('native-note');
        note.textContent = result.native_explanation || '';
        note.hidden = !note.textContent;
        const save = byId('save-example');
        save.hidden = !['retry', 'compare'].includes(result.outcome);
        save.disabled = false;
        save.textContent = 'Save correction';
        byId('save-status').textContent = '';
        byId('retry').textContent = task.twister ? 'Practice again' : 'Try again';
        byId('next-step').hidden = result.outcome === 'off_topic';
        byId('next-step').textContent = session.index + 1 === tasks.length ? 'Finish lesson' : 'Next exercise';
        status.textContent = '';
        answering = false;
        form.hidden = true;
        byId('repeat-practice').hidden = true;
        feedback.hidden = false;
        byId('feedback-title').focus();
    }

    byId('self-check').addEventListener('click', () => {
        if (!busy && answering) {
            showFeedback({...task.sample, status: 'self_check', outcome: 'compare'});
        }
    });

    byId('retry').addEventListener('click', () => {
        examplePlayer.stop();
        retries++;
        attemptId = newId();
        answering = true;
        byId('self-check').hidden = true;
        feedback.hidden = true;
        if (task.twister) {
            resetRepetitions();
            byId('repeat-practice').hidden = false;
            byId('count-repeat').focus();
        } else {
            form.hidden = false;
            answer.focus();
        }
    });

    byId('save-example').addEventListener('click', event => {
        const saved = saveCorrection(task, result, mode);
        event.currentTarget.textContent = saved ? 'Saved' : 'Saved temporarily';
        event.currentTarget.disabled = true;
        if (!saved) byId('save-status').textContent = 'Browser storage is unavailable.';
    });

    byId('next-step').addEventListener('click', () => {
        if (answering || !result || result.outcome === 'off_topic' || feedback.hidden) return;
        feedback.hidden = true;
        const finish = session.index + 1 === tasks.length;
        const independent = result.status === 'assessed' && result.outcome === 'correct'
            && !assisted && retries === 0 && (!task.audio || audioPlayed);
        let applied = false;
        const completed = updateProgress(data => {
            const current = data.sessions[key];
            if (!current || current.id !== session.id || current.index !== session.index) return;
            applied = true;
            applyResult(data, task, mode, firstMiss || result, independent, Boolean(reviewId));
            session.results.push({
                taskId: task.id, skill: task.skill, status: result.status, independent,
            });
            data.days[localDate()] = true;
            if (finish) {
                if (!reviewId) data.lessons[session.id] = {mode, level: settings.level};
                delete data.sessions[key];
            } else {
                session.index++;
                session.taskId = tasks[session.index].id;
                persist(data);
            }
        });
        if (!completed) byId('lesson-status').textContent = 'Browser storage is unavailable. Progress is temporary.';
        if (!applied) {
            if (readProgress().lessons[session.id]) {
                session.results.push({skill: task.skill, status: result.status});
                showRecap();
            } else {
                byId('exercise').hidden = true;
                load();
            }
            return;
        }
        if (finish) showRecap();
        else renderTask(true);
    });

    function showRecap() {
        player.stop();
        examplePlayer.stop();
        stopMic();
        byId('step-top').hidden = true;
        byId('exercise').hidden = true;
        byId('recap').hidden = false;
        byId('recap-title').textContent = reviewId ? 'Review complete' : 'Lesson complete';
        const assessed = session.results.filter(item => item.status === 'assessed').length;
        const checks = session.results.filter(item => item.status === 'self_check').length;
        const practiced = session.results.filter(item => item.status === 'practice').length;
        const count = (value, label) => value + ' ' + label + (value === 1 ? '' : 's');
        byId('recap-text').textContent = [
            assessed && count(assessed, 'checked answer'),
            checks && count(checks, 'self-check'),
            practiced && practiced + (practiced === 1 ? ' line practiced' : ' lines practiced'),
        ].filter(Boolean).join(' · ');
        const skills = [...new Set(session.results.map(item => item.skill))];
        byId('recap-list').replaceChildren(...skills.map(skill => element('li', skillLabel(skill))));
        byId('recap-title').focus();
    }

    window.addEventListener('pagehide', stopMic);
    window.addEventListener('pagehide', examplePlayer.stop);
    load();
}

function setupTalkTimer() {
    const button = byId('talk-timer');
    if (!button) return () => {};
    const display = byId('timer-display');
    const status = byId('timer-status');
    let timer;
    let deadline;

    function reset() {
        clearInterval(timer);
        timer = undefined;
        display.textContent = '';
        status.textContent = '';
        button.textContent = 'Start 1-minute timer';
    }

    function tick() {
        const remaining = Math.max(0, Math.ceil((deadline - Date.now()) / 1000));
        if (remaining === 0) {
            reset();
            status.textContent = 'One minute is up. You can finish your answer when you’re ready.';
            return;
        }
        display.textContent = Math.floor(remaining / 60) + ':' + String(remaining % 60).padStart(2, '0');
    }

    button.addEventListener('click', () => {
        if (timer !== undefined) {
            reset();
            return;
        }
        deadline = Date.now() + 60000;
        button.textContent = 'Stop timer';
        status.textContent = '';
        tick();
        timer = setInterval(tick, 250);
    });
    window.addEventListener('pagehide', reset);
    return reset;
}
