const storageKey = 'speakup.progress.v1';
const levels = ['beginner', 'intermediate', 'advanced'];
const languages = ['English', 'Telugu', 'Hindi', 'Tamil', 'Spanish', 'French'];
const goals = ['Everyday English', 'Work & interviews', 'Writing', 'Pronunciation'];
let inMemory;
let storageUnavailable = false;

export function readProgress() {
    if (storageUnavailable && inMemory) return inMemory;
    try {
        const saved = JSON.parse(localStorage.getItem(storageKey));
        if (saved?.version === 1) return saved;
        if (inMemory) return inMemory;
        const formerLanguage = localStorage.getItem('sn_native_lang');
        return defaults(languages.includes(formerLanguage) ? formerLanguage : 'English');
    } catch {
        return inMemory || defaults('English');
    }
}

function defaults(language) {
    return {
        version: 1, settings: {level: 'beginner', language, goal: 'Everyday English', slowAudio: false},
        sessions: {}, lessons: {}, days: {}, reviews: {}, corrections: {}, independent: {},
    };
}

export function updateProgress(change) {
    const data = readProgress();
    change(data);
    inMemory = data;
    try {
        localStorage.setItem(storageKey, JSON.stringify(data));
        storageUnavailable = false;
        return true;
    } catch {
        storageUnavailable = true;
        return false;
    }
}

export function setSettings(form) {
    return updateProgress(data => {
        const {goal, level, language, slowAudio} = form.elements;
        data.settings = {
            goal: goals.includes(goal.value) ? goal.value : 'Everyday English',
            level: levels.includes(level.value) ? level.value : 'beginner',
            language: languages.includes(language.value) ? language.value : 'English',
            slowAudio: slowAudio.checked,
        };
    });
}

export function localDate(offset = 0) {
    const date = new Date();
    date.setDate(date.getDate() + offset);
    const pad = number => String(number).padStart(2, '0');
    return [date.getFullYear(), pad(date.getMonth() + 1), pad(date.getDate())].join('-');
}

export function skillLabel(skill) {
    const soundLabels = {'r-and-l': 'R and L', 's-and-sh': 'S and SH', 'th-sound': 'TH sounds'};
    if (Object.hasOwn(soundLabels, skill)) return soundLabels[skill];
    return skill.replaceAll('-', ' ').replace(/^./, char => char.toUpperCase());
}

export function applyResult(data, task, mode, result, independent, review) {
    const {skill, review_target: target} = task;
    if (independent) {
        data.independent[data.settings.level] ||= {};
        data.independent[data.settings.level][task.id] = true;
    }
    if (!review && (result.status !== 'assessed' || result.outcome !== 'retry' || data.reviews[skill])) return;
    const old = data.reviews[skill];
    if (independent && review && old?.due > localDate()) return;
    const stage = independent && review ? Math.min((old?.stage ?? -1) + 1, 3) : 0;
    if (stage === 3) {
        delete data.reviews[skill];
        return;
    }
    const days = [1, 3, 7];
    data.reviews[skill] = {
        skill, stage, due: localDate(days[stage]),
        target: target || {mode, id: task.id},
    };
}

export function saveCorrection(task, result, mode) {
    return updateProgress(data => {
        data.corrections[task.id] = {example: result.example, reason: result.reason, skill: task.skill};
        if (!data.reviews[task.skill]) {
            data.reviews[task.skill] = {
                skill: task.skill, stage: 0, due: localDate(1),
                target: task.review_target || {mode, id: task.id},
            };
        }
    });
}

export function newId() {
    return Array.from(crypto.getRandomValues(new Uint32Array(3)), number => number.toString(36)).join('-');
}
