const localeCodes = {English: 'en-US', Telugu: 'te-IN', Hindi: 'hi-IN', Tamil: 'ta-IN', Spanish: 'es-ES', French: 'fr-FR'};

export function createPlayer(status) {
    let active = null;
    window.speechSynthesis?.getVoices();

    function stop() {
        const current = active;
        if (!current) return;
        active = null;
        current.controller.abort();
        if (current.utterance) window.speechSynthesis.cancel();
        if (current.audio) {
            current.audio.pause();
            URL.revokeObjectURL(current.audio.src);
        }
        current.button.textContent = current.label;
        current.button.setAttribute('aria-pressed', 'false');
        status.textContent = '';
    }

    function play(button, text, language = 'English', slow = false) {
        const sameButton = active?.button === button;
        if (sameButton && active.ready) {
            playLoaded(active);
            return;
        }
        stop();
        if (sameButton) return;
        const item = {button, label: button.textContent, controller: new AbortController()};
        active = item;
        button.textContent = 'Stop audio';
        button.setAttribute('aria-pressed', 'true');
        const locale = localeCodes[language] || localeCodes.English;
        const synthesis = window.speechSynthesis;
        const voice = synthesis?.getVoices().find(candidate => candidate.lang.toLowerCase().startsWith(locale.slice(0, 2)));
        if (voice && window.SpeechSynthesisUtterance) {
            const utterance = new SpeechSynthesisUtterance(text);
            item.utterance = utterance;
            utterance.lang = locale;
            utterance.voice = voice;
            utterance.rate = slow ? 0.75 : 1;
            utterance.onend = () => { if (active === item) stop(); };
            utterance.onerror = () => { if (active === item) playRemote(item, text, language, slow); };
            synthesis.speak(utterance);
        } else {
            playRemote(item, text, language, slow);
        }
    }

    async function playRemote(item, text, language, slow) {
        status.textContent = 'Loading audio…';
        const timeout = setTimeout(() => item.controller.abort(), 9000);
        try {
            const response = await fetch('/api/speak', {
                method: 'POST', headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({text, language, slow}), signal: item.controller.signal,
            });
            if (!response.ok) throw new Error('Audio unavailable');
            const bytes = await response.blob();
            if (active !== item) return;
            item.audio = new Audio(URL.createObjectURL(bytes));
            item.audio.onended = () => { if (active === item) stop(); };
            item.audio.onerror = () => fail(item);
            await playLoaded(item);
        } catch {
            fail(item);
        } finally {
            clearTimeout(timeout);
        }
    }

    async function playLoaded(item) {
        item.ready = false;
        item.button.textContent = 'Stop audio';
        item.button.setAttribute('aria-pressed', 'true');
        try {
            await item.audio.play();
            if (active === item) status.textContent = '';
        } catch (error) {
            if (active !== item) return;
            if (error.name === 'NotAllowedError') {
                item.ready = true;
                item.button.textContent = 'Play audio';
                item.button.setAttribute('aria-pressed', 'false');
                status.textContent = 'Audio is ready. Tap Play audio.';
            } else {
                fail(item);
            }
        }
    }

    function fail(item) {
        if (active !== item) return;
        stop();
        status.textContent = 'Audio is unavailable. You can continue with the text.';
    }

    return {play, stop};
}

export function setupMic(button, answer, status, onStart) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
        button.hidden = true;
        answer.placeholder = 'Type your answer here';
        return () => {};
    }
    let recognition;
    let listening = false;
    let attempted = false;
    let latestMessage = '';

    function reset() {
        listening = false;
        button.textContent = 'Use microphone';
        button.removeAttribute('aria-pressed');
    }

    button.addEventListener('click', () => {
        if (listening) {
            recognition.stop();
            button.textContent = 'Finishing…';
            return;
        }
        onStart();
        try {
            const session = new SpeechRecognition();
            recognition = session;
            attempted = false;
            latestMessage = '';
            session.lang = 'en-IN';
            session.onresult = event => {
                if (recognition !== session) return;
                const transcript = event.results[0][0].transcript.trim();
                if (!transcript) return;
                attempted = true;
                const start = answer.selectionStart ?? answer.value.length;
                const end = answer.selectionEnd ?? start;
                const prefix = answer.value.slice(0, start);
                const suffix = answer.value.slice(end);
                answer.value = [prefix.trimEnd(), transcript, suffix.trimStart()].filter(Boolean).join(' ').slice(0, answer.maxLength);
                answer.dispatchEvent(new Event('input'));
                answer.focus();
            };
            session.onerror = event => {
                if (recognition !== session) return;
                latestMessage = event.error === 'not-allowed'
                    ? 'Microphone access was declined. You can type your answer.'
                    : 'Speech recognition is unavailable. You can type your answer.';
                status.textContent = latestMessage;
            };
            session.onend = () => {
                if (recognition !== session) return;
                reset();
                status.textContent = latestMessage || (attempted
                    ? 'Check the transcript before submitting.'
                    : 'No speech detected. Try again or type your answer.');
            };
            session.start();
            listening = true;
            button.textContent = 'Stop microphone';
            button.setAttribute('aria-pressed', 'true');
            status.textContent = 'Listening…';
        } catch {
            reset();
            status.textContent = 'Microphone unavailable. You can type your answer.';
        }
    });

    return () => {
        if (!listening) return;
        const session = recognition;
        recognition = null;
        reset();
        session.abort();
    };
}
