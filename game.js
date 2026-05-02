class FreeCellGame {
    constructor() {
        this.state = null;
        this.moveCount = 0;
        this.selectedCard = null;
        this.selectedStack = null;  // {colIdx: int, cards: array, numCards: int}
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
                    self.selectedCard = null;
                    self.selectedStack = null;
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
                self.selectedCard = null;
                self.selectedStack = null;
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
                self.selectedCard = null;
                self.selectedStack = null;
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
                    self.selectedCard = null;
                    self.selectedStack = null;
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
        var el = document.createElement('div');
        el.className = 'card ' + card.color;
        el.draggable = true;
        el.dataset.type = type;
        el.dataset.colIdx = colIdx;
        el.dataset.cardIdx = cardIdx;

        var rankStr = card.rank;
        if (card.rank === 1) rankStr = 'A';
        else if (card.rank === 11) rankStr = 'J';
        else if (card.rank === 12) rankStr = 'Q';
        else if (card.rank === 13) rankStr = 'K';
        var suitSymbol = card.symbol.slice(-1);

        el.innerHTML = '<div class="card-top"><span class="rank">' + rankStr + '</span><span class="suit">' + suitSymbol + '</span></div>' +
            '<div class="card-center">' + suitSymbol + '</div>' +
            '<div class="card-bottom"><span class="rank">' + rankStr + '</span><span class="suit">' + suitSymbol + '</span></div>';

        el.addEventListener('dragstart', function(e) {
            if (type === 'tableau') {
                // Tableau cards: drag the entire stack starting from this card
                var col = self.state.tableau[colIdx];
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
        });

        el.addEventListener('dragend', function() {
            el.classList.remove('dragging');
        });

        el.addEventListener('click', function(e) {
            e.stopPropagation();
            self.onCardClick(type, colIdx, cardIdx);
        });

        return el;
    }

    onCardClick(clickedType, clickedColIdx, clickedCardIdx) {
        if (clickedType !== 'tableau') {
            // For non-tableau, use single card selection
            if (!this.selectedCard) {
                this.selectedCard = { type: clickedType, colIdx: clickedColIdx };
                this.highlightSelected(clickedType, clickedColIdx);
            } else {
                this.tryMove(this.selectedCard, { type: clickedType, colIdx: clickedColIdx });
            }
            return;
        }

        // Tableau click - check if we're selecting a stack
        if (!this.selectedCard && !this.selectedStack) {
            // First click on tableau - select the stack starting from this card
            var col = this.state.tableau[clickedColIdx];
            if (col && clickedCardIdx >= 0 && clickedCardIdx < col.length) {
                // Select this card and all cards below it (higher index = higher in visual stack)
                var numCards = col.length - clickedCardIdx;
                this.selectedStack = {
                    colIdx: clickedColIdx,
                    cardIdx: clickedCardIdx,
                    numCards: numCards
                };
                this.highlightStack(clickedColIdx, clickedCardIdx);
            }
        } else if (this.selectedStack) {
            // We have a selected stack, try to move it
            if (this.selectedStack.colIdx === clickedColIdx) {
                // Clicking same column - deselect
                this.clearSelection();
            } else {
                // Try to move stack to new column
                this.moveStack(this.selectedStack.colIdx, clickedColIdx, this.selectedStack.numCards);
            }
        } else if (this.selectedCard) {
            // Single card selected
            if (this.selectedCard.colIdx === clickedColIdx) {
                this.clearSelection();
            } else {
                this.move(this.selectedCard.type, this.selectedCard.colIdx, clickedType, clickedColIdx);
            }
        }
    }

    highlightStack(colIdx, startCardIdx) {
        this.clearHighlights();
        var selector = '[data-type="tableau"][data-col-idx="' + colIdx + '"]';
        var cards = document.querySelectorAll(selector);
        // Highlight from startCardIdx to end
        cards.forEach(function(card) {
            var cardIdx = parseInt(card.dataset.cardIdx);
            if (cardIdx >= startCardIdx) {
                card.style.boxShadow = '0 0 0 3px #FFD700, 0 4px 15px rgba(0,0,0,0.4)';
            }
        });
    }

    highlightSelected(type, colIdx) {
        this.clearHighlights();
        var selector = '[data-type="' + type + '"][data-col-idx="' + colIdx + '"]';
        document.querySelectorAll(selector).forEach(function(el) {
            el.style.boxShadow = '0 0 0 3px #FFD700, 0 4px 15px rgba(0,0,0,0.4)';
        });
    }

    clearHighlights() {
        document.querySelectorAll('.card').forEach(function(card) { card.style.boxShadow = ''; });
    }

    clearSelection() {
        this.clearHighlights();
        this.selectedCard = null;
        this.selectedStack = null;
    }

    tryMove(from, to) {
        if (from.type === 'tableau' && to.type === 'tableau') {
            // Tableau to tableau - could be single or stack
            // For simplicity, use single card move for now
            this.move(from.type, from.colIdx, to.type, to.colIdx);
        } else {
            this.move(from.type, from.colIdx, to.type, to.colIdx);
        }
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
