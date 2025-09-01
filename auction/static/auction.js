document.addEventListener('DOMContentLoaded', () => {
  const socket = io('/auction');
  const placeBidBtn = document.getElementById('place-bid-btn');
  const bidAmountInput = document.getElementById('bid-amount');
  const highestBidElem = document.getElementById('highest-bid');
  const highestBidderElem = document.getElementById('highest-bidder');
  const bidMessageElem = document.getElementById('bid-message');
  const countdownElem = document.getElementById('countdown');

  let remainingTime = parseInt(countdownElem.textContent, 10);

  // Countdown timer
  const countdownInterval = setInterval(() => {
    if (remainingTime <= 0) {
      clearInterval(countdownInterval);
      countdownElem.textContent = 'Auction ended';
      placeBidBtn.disabled = true;
      bidAmountInput.disabled = true;
      bidMessageElem.textContent = 'Auction has ended. No more bids accepted.';
      return;
    }
    remainingTime -= 1;
    countdownElem.textContent = remainingTime;
  }, 1000);

  placeBidBtn.addEventListener('click', () => {
    const bidAmount = parseInt(bidAmountInput.value, 10);
    if (isNaN(bidAmount)) {
      bidMessageElem.textContent = 'Please enter a valid bid amount.';
      return;
    }
    socket.emit('place_bid', { bid_amount: bidAmount });
  });

  socket.on('bid_accepted', (data) => {
    highestBidElem.textContent = data.current_highest_bid;
    highestBidderElem.textContent = data.highest_bidder;
    bidMessageElem.textContent = 'Bid accepted!';
    bidAmountInput.value = '';
    bidAmountInput.min = data.current_highest_bid + 50000;
  });

  socket.on('bid_rejected', (data) => {
    bidMessageElem.textContent = data.message;
  });
});
