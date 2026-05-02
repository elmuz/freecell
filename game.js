class FreeCellGame {
    constructor() {
        this.state = null;
        this.moveCount = 0;
        this.initElements();
        this.bindEvents();
        this.newGame();
    }

    initElements() {
        this.freeCells = document.querySelectorAll('#free-cells .cell');
        this.foundations = document.querySelectorAll('#foundations .foundation');
        this.tableauColumns = document.querySelectorAll('#tableau .tableau-column');
        this.moveCounter = document.getElementById('move-counter');
        this.gameStatus = document.getElementById('game-status');
        this.winOverlay = document.getElementById('win-overlay');
        this.winMoves = document.getElementById('win-moves');
        this.hintToast = document.getElementById('hint-toast');
        this.hintText = document.getElementById('hint-text');
    }

    bindEvents() {
        var self = this;
        document.getElementById('btn-new-game').addEventListener('click', function() { self.newGame(); });
        document.getElementById('btn-undo').addEventListener('click', function() { self.undo(); });
        document.getElementById('btn-hint').addEventListener('click', function() { self.showHint(); });
        document.getElementById('btn-play-again').addEventListener('click', function() {
            self.winOverlay.classList.add('hidden');
            self.newGame();
        });
        document.addEventListener('keydown', function(e) {
            if (e.ctrlKey && e.key === 'z') {
                e.preventDefault();
                self.undo();
            }
        });
        this.setupDropZones();
    }

    setupDropZones() {
        var self = this;
        var allZones = [];
        allZones = allZones.concat(Array.from(this.freeCells));
        allZones = allZones.concat(Array.from(this.foundations));
        allZones = allZones.concat(Array.from(this.tableauColumns));
        
        allZones.forEach(function(zone) {
            zone.addEventListener('dragover', function(e) {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'move';
            });
            zone.addEventListener('dragenter', function() {
                zone.classList.add('drag-over');
            });
            zone.addEventListener('dragleave', function(e) {
                if (!zone.contains(e.relatedTarget)) {
                    zone.classList.remove('drag-over');
                }
            });
            zone.addEventListener('drop', function(e) {
                e.preventDefault();
                zone.classList.remove('drag-over');
                try {
                    var data = JSON.parse(e.dataTransfer.getData('text/plain'));
                    if (data) {
                        var toType = zone.dataset.type;
                        var toIdx = parseInt(zone.dataset.index);
                        if (toType && !isNaN(toIdx)) {
                            if (data.stackMove) {
                                self.moveStack(data.fromIdx, toIdx, data.numCards);
                            } else {
                                self.move(data.fromType, data.fromIdx, toType, toIdx);
                            }
                        }
                    }
                } catch (err) {
                    console.error('Drop error:', err);
                }
            });
        });
    }

    newGame() {
        var self = this;
        fetch('/api/new-game', { method: 'POST' })
            .then(function(resp) { return resp.json(); })
            .then(function(data) {
                if (data.success) {
                    self.state = data.state;
                    self.moveCount = 0;
                    self.updateMoveCounter();
                    self.render();
                    document.getElementById('btn-undo').disabled = true;
                    self.gameStatus.textContent = '';
                }
            })
            .catch(function(err) { console.error('Failed to start new game:', err); });
    }

    move(fromType, fromIdx, toType, toIdx) {
        var self = this;
        var payload = {
            from_type: fromType,
            from_idx: fromIdx,
            to_type: toType,
            to_idx: toIdx
        };
        fetch('/api/move', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
        .then(function(resp) { return resp.json(); })
        .then(function(data) {
            if (data.success) {
                self.state = data.state;
                self.moveCount++;
                self.updateMoveCounter();
                self.render();
                document.getElementById('btn-undo').disabled = false;
                if (self.state.won) self.showWin();
            } else {
                self.showMessage(data.message || 'Invalid move');
            }
        })
        .catch(function(err) { console.error('Failed to make move:', err); });
    }

    moveStack(fromCol, toCol, numCards) {
        var self = this;
        console.log('moveStack (supermove) called:', { fromCol, toCol, numCards });
        console.log('Source column state:', this.state.tableau[fromCol]);
        var payload = {
            from_col: fromCol,
            to_col: toCol,
            num_cards: numCards
        };
        fetch('/api/supermove', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload)
        })
        .then(function(resp) { return resp.json(); })
        .then(function(data) {
            console.log('supermove response:', data);
            if (data.success) {
                self.state = data.state;
                self.moveCount++;
                self.updateMoveCounter();
                self.render();
                document.getElementById('btn-undo').disabled = false;
                if (self.state.won) self.showWin();
            } else {
                self.showMessage(data.message || 'Invalid stack move');
            }
        })
        .catch(function(err) { console.error('Failed to make stack move:', err); });
    }

    undo() {
        var self = this;
        fetch('/api/undo', { method: 'POST' })
            .then(function(resp) { return resp.json(); })
            .then(function(data) {
                if (data.success) {
                    self.state = data.state;
                    self.moveCount = Math.max(0, self.moveCount - 1);
                    self.updateMoveCounter();
                    self.render();
                    if (self.state.move_count === 0) {
                        document.getElementById('btn-undo').disabled = true;
                    }
                }
            })
            .catch(function(err) { console.error('Failed to undo:', err); });
    }

    showHint() {
        var self = this;
        fetch('/api/hint')
            .then(function(resp) { return resp.json(); })
            .then(function(data) {
                if (data.success && data.hints.length > 0) {
                    self.hintText.textContent = data.hints[0];
                    self.hintToast.classList.remove('hidden');
                    setTimeout(function() { self.hintToast.classList.add('hidden'); }, 3000);
                } else {
                    self.hintText.textContent = 'No hints available';
                    self.hintToast.classList.remove('hidden');
                    setTimeout(function() { self.hintToast.classList.add('hidden'); }, 2000);
                }
            })
            .catch(function(err) { console.error('Failed to get hint:', err); });
    }

    render() {
        this.renderFreeCells();
        this.renderFoundations();
        this.renderTableau();
    }

    renderFreeCells() {
        var self = this;
        this.freeCells.forEach(function(cell, idx) {
            cell.innerHTML = '';
            var card = self.state.free_cells[idx];
            if (card) {
                cell.appendChild(self.createCardElement(card, 'freecell', idx, 0));
            }
        });
    }

    renderFoundations() {
        var self = this;
        this.foundations.forEach(function(foundation, idx) {
            foundation.innerHTML = '';
            var cards = self.state.foundations[idx];
            if (cards.length > 0) {
                foundation.appendChild(self.createCardElement(cards[cards.length - 1], 'foundation', idx, cards.length - 1));
            } else {
                var label = document.createElement('span');
                label.className = 'suit-label';
                label.textContent = ['♣', '♦', '♥', '♠'][idx];
                foundation.appendChild(label);
            }
        });
    }

    renderTableau() {
        var self = this;
        this.tableauColumns.forEach(function(col, colIdx) {
            col.innerHTML = '';
            var cards = self.state.tableau[colIdx];
            cards.forEach(function(card, cardIdx) {
                var el = self.createCardElement(card, 'tableau', colIdx, cardIdx);
                el.style.top = (cardIdx * 40) + 'px';
                col.appendChild(el);
            });
        });
    }

    createCardElement(card, type, colIdx, cardIdx) {
        var self = this;
        var el = this._createCardHTML(card);
        el.draggable = true;
        el.dataset.type = type;
        el.dataset.colIdx = colIdx;
        el.dataset.cardIdx = cardIdx;

        el.addEventListener('dragstart', function(e) {
            var col = type === 'tableau' ? self.state.tableau[colIdx] : null;
            if (type === 'tableau') {
                // Tableau cards: drag the entire stack starting from this card
                var numCards = col.length - cardIdx;
                // Only use stack move if dragging multiple cards
                if (numCards > 1) {
                    e.dataTransfer.setData('text/plain', JSON.stringify({
                        fromType: type,
                        fromIdx: colIdx,
                        stackMove: true,
                        numCards: numCards
                    }));
                } else {
                    // Single card from tableau - use normal move
                    e.dataTransfer.setData('text/plain', JSON.stringify({ fromType: type, fromIdx: colIdx }));
                }
            } else {
                // Free cells/foundations: single card move
                e.dataTransfer.setData('text/plain', JSON.stringify({ fromType: type, fromIdx: colIdx }));
            }
            e.dataTransfer.effectAllowed = 'move';
            el.classList.add('dragging');

            // Create custom drag image
            var numCards = type === 'tableau' ? (col.length - cardIdx) : 1;
            var dragImage = self.createDragImage(type, colIdx, cardIdx, numCards);
            e.dataTransfer.setDragImage(dragImage, 50, 20);
            // Clean up after drag ends
            el.addEventListener('dragend', function() {
                if (dragImage.parentNode) {
                    document.body.removeChild(dragImage);
                }
            }, { once: true });
        });

        el.addEventListener('dragend', function() {
            el.classList.remove('dragging');
        });

        return el;
    }

    createDragImage(type, colIdx, cardIdx, numCards) {
        var canvas = document.createElement('canvas');
        canvas.width = 90;
        canvas.height = numCards > 1 ? (numCards * 40 + 140) : 180;
        var ctx = canvas.getContext('2d');
        ctx.fillStyle = '#fff';
        ctx.fillRect(0, 0, 90, canvas.height);

        if (type === 'tableau' && numCards > 1) {
            var col = this.state.tableau[colIdx];
            var startIndex = col.length - numCards;
            for (var i = startIndex; i < col.length; i++) {
                this._drawCardOnCanvas(ctx, col[i], (i - startIndex) * 40, canvas.height);
            }
        } else {
            var card = this._getCard(type, colIdx, cardIdx);
            if (card) this._drawCardOnCanvas(ctx, card, 0, canvas.height);
        }

        return canvas;
    }

    _drawCardOnCanvas(ctx, card, yOffset, totalHeight) {
        var y = yOffset;
        // Card background
        ctx.fillStyle = '#fff';
        ctx.fillRect(0, y, 90, 180);
        ctx.strokeStyle = '#333';
        ctx.lineWidth = 1;
        ctx.strokeRect(0, y, 90, 180);

        var color = card.color === 'red' ? '#e00' : '#000';
        ctx.fillStyle = color;
        ctx.font = 'bold 14px Arial';
        var rankStr = card.rank === 1 ? 'A' : card.rank === 11 ? 'J' : card.rank === 12 ? 'Q' : card.rank === 13 ? 'K' : String(card.rank);
        var suitSymbol = card.symbol.slice(-1);

        // Top-left
        ctx.fillText(rankStr, 5, y + 15);
        ctx.fillText(suitSymbol, 5, y + 28);

        // Center (large)
        ctx.font = 'bold 32px Arial';
        ctx.fillText(suitSymbol, 30, y + 95);

        // Bottom-right (upside down)
        ctx.save();
        ctx.translate(80, y + 165);
        ctx.rotate(Math.PI);
        ctx.font = 'bold 14px Arial';
        ctx.fillText(rankStr, 0, 0);
        ctx.fillText(suitSymbol, 0, 13);
        ctx.restore();
    }

    _getCard(type, colIdx, cardIdx) {
        if (type === 'tableau') {
            return this.state.tableau[colIdx][cardIdx];
        } else if (type === 'freecell') {
            return this.state.free_cells[colIdx];
        } else if (type === 'foundation') {
            var fcol = this.state.foundations[colIdx];
            return fcol[fcol.length - 1];
        }
        return null;
    }

    _createCardHTML(card) {
        var el = document.createElement('div');
        el.className = 'card ' + card.color;

        var rankStr = card.rank;
        if (card.rank === 1) rankStr = 'A';
        else if (card.rank === 11) rankStr = 'J';
        else if (card.rank === 12) rankStr = 'Q';
        else if (card.rank === 13) rankStr = 'K';
        var suitSymbol = card.symbol.slice(-1);

        el.innerHTML = '<div class="card-top"><span class="rank">' + rankStr + '</span><span class="suit">' + suitSymbol + '</span></div>' +
            '<div class="card-center">' + suitSymbol + '</div>' +
            '<div class="card-bottom"><span class="rank">' + rankStr + '</span><span class="suit">' + suitSymbol + '</span></div>';

        return el;
    }

    updateMoveCounter() {
        this.moveCounter.textContent = 'Moves: ' + this.moveCount;
    }

    showWin() {
        this.winMoves.textContent = this.moveCount;
        this.gameStatus.textContent = 'You won!';
        var self = this;
        setTimeout(function() { self.winOverlay.classList.remove('hidden'); }, 500);
    }

    showMessage(msg) {
        var toast = document.createElement('div');
        toast.className = 'message-toast';
        toast.textContent = msg;
        toast.style.cssText = 'position:fixed;top:100px;left:50%;transform:translateX(-50%);background:rgba(255,0,0,0.8);color:white;padding:15px 30px;border-radius:10px;z-index:9999;';
        document.body.appendChild(toast);
        setTimeout(function() { toast.remove(); }, 2000);
    }
}

document.addEventListener('DOMContentLoaded', function() {
    window.game = new FreeCellGame();
});
