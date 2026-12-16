let currentRequestId = null;

function showLoading() {
    document.getElementById('resultArea').innerHTML =
        '<div class="loader">⏳ AI is thinking &amp; simplifying (10-15 sec)... please wait</div>';
}

function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value).replace(/[&<>"']/g, function (ch) {
        switch (ch) {
            case '&': return '&amp;';
            case '<': return '&lt;';
            case '>': return '&gt;';
            case '"': return '&quot;';
            case "'": return '&#39;';
            default: return ch;
        }
    });
}

function isSafeAudioUrl(url) {
    return typeof url === 'string' && url.startsWith('/static/');
}

function attachCopyButtons() {
    document.querySelectorAll('.info-card p').forEach((p) => {
        if (p.parentNode.querySelector('.copy-btn')) return;
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.textContent = '📋 Copy';
        btn.className = 'copy-btn';
        btn.onclick = () => {
            if (navigator.clipboard && navigator.clipboard.writeText) {
                navigator.clipboard.writeText(p.innerText);
            }
            btn.textContent = '✅ Copied!';
            setTimeout(() => { btn.textContent = '📋 Copy'; }, 1500);
        };
        p.parentNode.appendChild(btn);
    });
}

function setupFeedback(requestId) {
    const existing = document.querySelector('.feedback-section');
    if (existing) existing.remove();

    const feedbackHtml = `
        <div class="feedback-section">
            <strong>📝 Was this information helpful?</strong>
            <div class="stars" id="starContainer">
                <span class="star" data-value="1">★</span>
                <span class="star" data-value="2">★</span>
                <span class="star" data-value="3">★</span>
                <span class="star" data-value="4">★</span>
                <span class="star" data-value="5">★</span>
            </div>
            <textarea id="feedbackComment" rows="2" maxlength="1000" placeholder="Optional: any suggestions or issues?"></textarea>
            <button type="button" id="submitFeedback" class="feedback-submit">Submit Feedback</button>
            <p class="feedback-note">Your feedback helps us improve.</p>
        </div>
    `;
    const audioPlayer = document.querySelector('.audio-player');
    if (audioPlayer) {
        audioPlayer.insertAdjacentHTML('afterend', feedbackHtml);
    } else {
        document.getElementById('resultArea').insertAdjacentHTML('beforeend', feedbackHtml);
    }

    let selectedRating = 0;
    const stars = document.querySelectorAll('.star');
    stars.forEach((star) => {
        star.addEventListener('click', () => {
            selectedRating = parseInt(star.getAttribute('data-value'), 10);
            stars.forEach((s) => {
                const val = parseInt(s.getAttribute('data-value'), 10);
                if (val <= selectedRating) s.classList.add('selected');
                else s.classList.remove('selected');
            });
        });
    });

    document.getElementById('submitFeedback').addEventListener('click', async () => {
        if (selectedRating === 0) {
            alert('Please select a rating (1 to 5 stars).');
            return;
        }
        const comment = document.getElementById('feedbackComment').value;
        try {
            const res = await fetch('/feedback', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    request_id: requestId,
                    rating: selectedRating,
                    comment: comment
                })
            });
            const data = await res.json();
            if (res.ok && data.status === 'success') {
                alert('Thank you for your feedback!');
                const submitBtn = document.getElementById('submitFeedback');
                submitBtn.disabled = true;
                submitBtn.innerText = 'Feedback Sent';
            } else {
                alert('Error: ' + (data.error || 'Unknown error'));
            }
        } catch (err) {
            alert('Network error: ' + err.message);
        }
    });
}

function displayResult(data) {
    const resultArea = document.getElementById('resultArea');
    if (data.error) {
        resultArea.innerHTML = `<div class="loader loader-error">❌ Error: ${escapeHtml(data.error)}</div>`;
        return;
    }

    currentRequestId = data.request_id;
    const audioBlock = isSafeAudioUrl(data.voice_url)
        ? `<audio controls src="${escapeHtml(data.voice_url)}"></audio>
           <p class="audio-note">🔊 Audio matches the Telugu text above.</p>`
        : '<p class="audio-note">🔇 Audio narration is currently unavailable; please read the Telugu summary above.</p>';

    const html = `
        <div class="lang-head">🇬🇧 English (Simplified)</div>
        <div class="grid-2">
            <div class="info-card"><h4>✅ Eligibility</h4><p>${escapeHtml(data.simplified.eligibility)}</p></div>
            <div class="info-card"><h4>💰 Benefits</h4><p>${escapeHtml(data.simplified.benefits)}</p></div>
            <div class="info-card"><h4>📄 Documents required</h4><p>${escapeHtml(data.simplified.documents)}</p></div>
            <div class="info-card"><h4>📌 Application steps</h4><p>${escapeHtml(data.simplified.steps)}</p></div>
        </div>
        <div class="lang-head">🇮🇳 తెలుగు (Telugu Translation)</div>
        <div class="grid-2">
            <div class="info-card"><h4>✅ అర్హత</h4><p>${escapeHtml(data.telugu.eligibility)}</p></div>
            <div class="info-card"><h4>💰 ప్రయోజనాలు</h4><p>${escapeHtml(data.telugu.benefits)}</p></div>
            <div class="info-card"><h4>📄 అవసరమైన పత్రాలు</h4><p>${escapeHtml(data.telugu.documents)}</p></div>
            <div class="info-card"><h4>📌 దరఖాస్తు దశలు</h4><p>${escapeHtml(data.telugu.steps)}</p></div>
        </div>
        <div class="audio-player">
            <strong>🎧 తెలుగులో వినండి / Listen in Telugu</strong><br>
            ${audioBlock}
        </div>
        <div class="disclaimer">⚠️ AI-generated summary. Always verify with official sources.</div>
    `;
    resultArea.innerHTML = html;
    attachCopyButtons();
    setupFeedback(currentRequestId);
}

async function handleDropdown() {
    const schemeName = document.getElementById('schemeSelect').value;
    if (!schemeName) {
        alert('Please select a scheme.');
        return;
    }
    showLoading();
    try {
        const res = await fetch('/simplify', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ scheme_name: schemeName })
        });
        const data = await res.json();
        displayResult(data);
    } catch (err) {
        document.getElementById('resultArea').innerHTML =
            `<div class="loader loader-error">⚠️ Error: ${escapeHtml(err.message)}</div>`;
    }
}

async function handleUpload() {
    const file = document.getElementById('pdfUpload').files[0];
    if (!file) {
        alert('Select a PDF.');
        return;
    }
    if (!file.name.toLowerCase().endsWith('.pdf')) {
        alert('Only PDF files.');
        return;
    }
    showLoading();
    const formData = new FormData();
    formData.append('document', file);
    try {
        const res = await fetch('/simplify', { method: 'POST', body: formData });
        const data = await res.json();
        displayResult(data);
    } catch (err) {
        document.getElementById('resultArea').innerHTML =
            `<div class="loader loader-error">❌ Upload error: ${escapeHtml(err.message)}</div>`;
    }
}

document.getElementById('dropdownBtn').addEventListener('click', handleDropdown);
document.getElementById('uploadBtn').addEventListener('click', handleUpload);
document.getElementById('schemeSelect').addEventListener('change', function () {
    if (this.value) handleDropdown();
});
