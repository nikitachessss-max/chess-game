const PIECE_SYMBOLS = {
    'K': '♔', 'Q': '♕', 'R': '♖', 'B': '♗', 'N': '♘', 'P': '♙',
    'k': '♚', 'q': '♛', 'r': '♜', 'b': '♝', 'n': '♞', 'p': '♟',
};

const FILES = ['a', 'b', 'c', 'd', 'e', 'f', 'g', 'h'];
const RANKS = ['1', '2', '3', '4', '5', '6', '7', '8'];

let ws = null;
let selectedSquare = null;
let legalMoves = [];
let currentFen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
let gameStatus = INITIAL_STATUS;
let myColor = MY_COLOR;
let currentTurn = 'white';
let whiteTime = TIME_CONTROL;
let blackTime = TIME_CONTROL;
let lastMoveFrom = null;
let lastMoveTo = null;
let isCheck = false;
let movesList = [];
let timerInterval = null;

// ─── Board rendering ───

function parseFen(fen) {
    const board = [];
    const rows = fen.split(' ')[0].split('/');
    for (let r = 0; r < 8; r++) {
        board[r] = [];
        let col = 0;
        for (const ch of rows[r]) {
            if (ch >= '1' && ch <= '8') {
                for (let i = 0; i < parseInt(ch); i++) {
                    board[r][col++] = null;
                }
            } else {
                board[r][col++] = ch;
            }
        }
    }
    return board;
}

function squareName(row, col) {
    if (myColor === 'black') {
        return FILES[7 - col] + RANKS[row];
    }
    return FILES[col] + RANKS[7 - row];
}

function renderBoard() {
    const boardEl = document.getElementById('board');
    boardEl.innerHTML = '';
    const pieces = parseFen(currentFen);

    for (let displayRow = 0; displayRow < 8; displayRow++) {
        for (let displayCol = 0; displayCol < 8; displayCol++) {
            let row, col;
            if (myColor === 'black') {
                row = 7 - displayRow;
                col = 7 - displayCol;
            } else {
                row = displayRow;
                col = displayCol;
            }

            const sq = document.createElement('div');
            const name = squareName(displayRow, displayCol);
            const isLight = (row + col) % 2 === 0;
            sq.className = 'square ' + (isLight ? 'light' : 'dark');
            sq.dataset.square = name;

            if (name === lastMoveFrom || name === lastMoveTo) {
                sq.classList.add('last-move');
            }
            if (name === selectedSquare) {
                sq.classList.add('selected');
            }
            if (legalMoves.includes(name)) {
                const piece = pieces[row][col];
                sq.classList.add(piece ? 'legal-capture' : 'legal-move');
            }

            if (isCheck) {
                const piece = pieces[row][col];
                if (piece) {
                    const isWhiteKing = piece === 'K' && currentTurn === 'white';
                    const isBlackKing = piece === 'k' && currentTurn === 'black';
                    if (isWhiteKing || isBlackKing) {
                        sq.classList.add('check');
                    }
                }
            }

            const piece = pieces[row][col];
            if (piece) {
                const span = document.createElement('span');
                span.className = 'piece';
                span.textContent = PIECE_SYMBOLS[piece];
                sq.appendChild(span);
            }

            if (displayCol === 0) {
                const coord = document.createElement('span');
                coord.className = 'coord coord-rank';
                coord.textContent = name[1];
                sq.appendChild(coord);
            }
            if (displayRow === 7) {
                const coord = document.createElement('span');
                coord.className = 'coord coord-file';
                coord.textContent = name[0];
                sq.appendChild(coord);
            }

            sq.addEventListener('click', () => onSquareClick(name));
            boardEl.appendChild(sq);
        }
    }
}

// ─── Interaction ───

function onSquareClick(squareName) {
    if (gameStatus !== 'active') return;
    if (currentTurn !== myColor) return;

    if (selectedSquare) {
        if (legalMoves.includes(squareName)) {
            sendMove(selectedSquare, squareName);
            selectedSquare = null;
            legalMoves = [];
            renderBoard();
            return;
        }
        selectedSquare = null;
        legalMoves = [];
    }

    const pieces = parseFen(currentFen);
    const file = FILES.indexOf(squareName[0]);
    const rank = parseInt(squareName[1]) - 1;
    const row = 7 - rank;
    const piece = pieces[row][file];

    if (piece) {
        const isWhitePiece = piece === piece.toUpperCase();
        if ((myColor === 'white' && isWhitePiece) || (myColor === 'black' && !isWhitePiece)) {
            selectedSquare = squareName;
            ws.send(JSON.stringify({ type: 'get_legal_moves', square: squareName }));
            renderBoard();
            return;
        }
    }

    renderBoard();
}

function sendMove(from, to) {
    if (ws && ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify({ type: 'move', from, to }));
    }
}

// ─── Timer ───

function formatTime(seconds) {
    if (seconds <= 0) return '0:00';
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return m + ':' + (s < 10 ? '0' : '') + s;
}

function updateTimerDisplay() {
    const myTimerEl = document.getElementById('my-timer');
    const oppTimerEl = document.getElementById('opponent-timer');

    const myTime = myColor === 'white' ? whiteTime : blackTime;
    const oppTime = myColor === 'white' ? blackTime : whiteTime;

    myTimerEl.textContent = formatTime(myTime);
    oppTimerEl.textContent = formatTime(oppTime);

    myTimerEl.classList.toggle('low-time', myTime < 30 && myTime > 0);
    oppTimerEl.classList.toggle('low-time', oppTime < 30 && oppTime > 0);

    myTimerEl.classList.toggle('active-timer', currentTurn === myColor && gameStatus === 'active');
    oppTimerEl.classList.toggle('active-timer', currentTurn !== myColor && gameStatus === 'active');
}

function startLocalTimer() {
    if (timerInterval) clearInterval(timerInterval);
    if (gameStatus !== 'active') return;

    timerInterval = setInterval(() => {
        if (currentTurn === 'white') {
            whiteTime = Math.max(0, whiteTime - 0.1);
        } else {
            blackTime = Math.max(0, blackTime - 0.1);
        }
        updateTimerDisplay();
    }, 100);
}

// ─── Moves list ───

function renderMoves() {
    const el = document.getElementById('moves-list');
    el.innerHTML = '';
    for (let i = 0; i < movesList.length; i += 2) {
        const row = document.createElement('div');
        row.className = 'move-row';

        const num = document.createElement('span');
        num.className = 'move-number';
        num.textContent = Math.floor(i / 2 + 1) + '.';
        row.appendChild(num);

        const w = document.createElement('span');
        w.className = 'move-white';
        w.textContent = movesList[i] || '';
        row.appendChild(w);

        if (movesList[i + 1]) {
            const b = document.createElement('span');
            b.className = 'move-black';
            b.textContent = movesList[i + 1];
            row.appendChild(b);
        }

        el.appendChild(row);
    }
    el.scrollTop = el.scrollHeight;
}

// ─── Chat ───

function addChatMessage(username, message, isSystem) {
    const el = document.getElementById('chat-messages');
    const div = document.createElement('div');
    div.className = 'chat-msg' + (isSystem ? ' system-msg' : '');
    if (isSystem) {
        div.textContent = message;
    } else {
        div.innerHTML = '<span class="chat-author">' + escapeHtml(username) + ':</span> ' + escapeHtml(message);
    }
    el.appendChild(div);
    el.scrollTop = el.scrollHeight;
}

function sendChat() {
    const input = document.getElementById('chat-input');
    const msg = input.value.trim();
    if (!msg || !ws || ws.readyState !== WebSocket.OPEN) return;
    ws.send(JSON.stringify({ type: 'chat', message: msg }));
    input.value = '';
}

function escapeHtml(text) {
    const div = document.createElement('div');
    div.textContent = text;
    return div.innerHTML;
}

// ─── Copy link ───

function copyLink() {
    const input = document.getElementById('invite-link');
    if (input) {
        input.select();
        navigator.clipboard.writeText(input.value).then(() => {
            const btn = input.nextElementSibling;
            btn.textContent = 'Скопировано!';
            setTimeout(() => btn.textContent = 'Копировать', 2000);
        });
    }
}

// ─── Resign ───

function resign() {
    if (gameStatus !== 'active') return;
    if (confirm('Вы уверены, что хотите сдаться?')) {
        ws.send(JSON.stringify({ type: 'resign' }));
    }
}

// ─── Game over modal ───

function showGameOver(data) {
    gameStatus = 'finished';
    if (timerInterval) clearInterval(timerInterval);

    const modal = document.getElementById('game-over-modal');
    const title = document.getElementById('modal-title');
    const message = document.getElementById('modal-message');

    const reasons = {
        'checkmate': 'Мат',
        'stalemate': 'Пат — ничья',
        'time': 'Время вышло',
        'resignation': 'Сдача',
        'insufficient_material': 'Недостаточно фигур — ничья',
        'fifty_moves': 'Правило 50 ходов — ничья',
        'repetition': 'Троекратное повторение — ничья',
    };

    const reason = reasons[data.reason] || data.reason;

    if (data.winner) {
        const isMyWin = data.winner === myColor;
        title.textContent = isMyWin ? 'Победа!' : 'Поражение';
        message.textContent = reason;
    } else {
        title.textContent = 'Ничья';
        message.textContent = reason;
    }

    modal.style.display = 'flex';
}

// ─── WebSocket ───

function connectWebSocket() {
    const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const url = protocol + '//' + location.host + '/ws/' + INVITE_CODE;
    ws = new WebSocket(url);

    ws.onopen = () => {
        addChatMessage('', 'Подключение установлено', true);
    };

    ws.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleMessage(data);
    };

    ws.onclose = () => {
        addChatMessage('', 'Соединение потеряно. Обновите страницу.', true);
        if (timerInterval) clearInterval(timerInterval);
    };

    ws.onerror = () => {
        addChatMessage('', 'Ошибка соединения', true);
    };
}

function handleMessage(data) {
    switch (data.type) {
        case 'connected':
            myColor = data.color;
            currentTurn = data.turn;
            whiteTime = data.white_time;
            blackTime = data.black_time;
            currentFen = data.fen;
            gameStatus = data.status;
            isCheck = data.is_check || false;
            movesList = data.moves || [];
            renderBoard();
            renderMoves();
            updateTimerDisplay();
            if (gameStatus === 'active') startLocalTimer();
            break;

        case 'opponent_connected':
            addChatMessage('', data.username + ' подключился', true);
            break;

        case 'opponent_disconnected':
            addChatMessage('', data.username + ' отключился', true);
            break;

        case 'move_made':
            currentFen = data.fen;
            currentTurn = data.turn;
            whiteTime = data.white_time;
            blackTime = data.black_time;
            gameStatus = data.status;
            isCheck = data.is_check || false;
            movesList = data.moves || [];
            if (data.move && data.move.length >= 4) {
                lastMoveFrom = data.move.substring(0, 2);
                lastMoveTo = data.move.substring(2, 4);
            }
            selectedSquare = null;
            legalMoves = [];

            if (gameStatus === 'waiting') {
                document.getElementById('status-panel').innerHTML =
                    '<div class="game-status" id="game-status">Игра идёт</div>';
                gameStatus = 'active';
            }

            renderBoard();
            renderMoves();
            updateTimerDisplay();
            startLocalTimer();

            const statusEl = document.getElementById('game-status');
            if (statusEl) {
                if (isCheck) {
                    statusEl.textContent = 'Шах!';
                } else {
                    statusEl.textContent = currentTurn === myColor ? 'Ваш ход' : 'Ход соперника';
                }
            }
            break;

        case 'legal_moves':
            if (data.square === selectedSquare) {
                legalMoves = data.moves;
                renderBoard();
            }
            break;

        case 'game_over':
            currentFen = data.fen || currentFen;
            whiteTime = data.white_time ?? whiteTime;
            blackTime = data.black_time ?? blackTime;
            movesList = data.moves || movesList;
            isCheck = false;
            renderBoard();
            renderMoves();
            updateTimerDisplay();
            showGameOver(data);
            break;

        case 'chat':
            addChatMessage(data.username, data.message, false);
            break;

        case 'error':
            addChatMessage('', 'Ошибка: ' + data.message, true);
            break;

        case 'game_state':
            currentFen = data.fen;
            currentTurn = data.turn;
            whiteTime = data.white_time;
            blackTime = data.black_time;
            gameStatus = data.status;
            isCheck = data.is_check || false;
            movesList = data.moves || [];
            renderBoard();
            renderMoves();
            updateTimerDisplay();
            if (gameStatus === 'active') startLocalTimer();

            if (data.status === 'active') {
                document.getElementById('status-panel').innerHTML =
                    '<div class="game-status" id="game-status">' +
                    (currentTurn === myColor ? 'Ваш ход' : 'Ход соперника') +
                    '</div>';
            }
            break;
    }
}

// ─── Init ───

document.addEventListener('DOMContentLoaded', () => {
    renderBoard();
    updateTimerDisplay();
    connectWebSocket();

    document.getElementById('chat-input').addEventListener('keydown', (e) => {
        if (e.key === 'Enter') sendChat();
    });
});
