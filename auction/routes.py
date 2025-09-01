from flask import render_template, session, redirect, url_for, flash, request
from flask_login import login_required, current_user
from flask_socketio import emit, join_room, leave_room
from datetime import datetime, timedelta
from . import auction_bp, socketio
from db import get_db_connection

from flask import render_template, session, redirect, url_for, flash, request
from flask_login import login_required, current_user
from flask_socketio import emit, join_room, leave_room
from datetime import datetime, timedelta
from . import auction_bp, socketio

# Store auction states per property
auctions = {}
min_increment = 1000

def mask_bidder_name(username):
    # Mask username as "Bidder X"
    return f"Bidder {username[-1]}" if username else "Bidder"

@auction_bp.route('/auction')
@login_required
def auction():
    if not getattr(current_user, 'is_approved', False):
        flash('You are not approved to access the auction.')
        return redirect(url_for('home'))
    # For simplicity, redirect to auctions listing or implement as needed
    return redirect(url_for('auctions'))

@auction_bp.route('/bidding_room/<int:property_id>')
@login_required
def bidding_room(property_id):
    import json
    from datetime import datetime, timedelta
    if not getattr(current_user, 'is_approved', False):
        flash('You are not approved to access the bidding room.')
        return redirect(url_for('home'))

    # Fetch property details from DB
    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()
    conn.close()
    if not property:
        flash('Property not found.')
        return redirect(url_for('auctions'))

    if not property['bidding_active']:
        flash('Bidding is not active for this property.')
        return redirect(url_for('auctions'))

    # Parse images JSON string to list
    images = []
    if property['images']:
        try:
            images = json.loads(property['images'])
        except Exception:
            images = []

    # Initialize auction state if not exists
    if property_id not in auctions:
        auction_end_time = None
        if 'auction_end_time' in property and property['auction_end_time']:
            try:
                auction_end_time = datetime.strptime(property['auction_end_time'], '%Y-%m-%d %H:%M:%S')
            except Exception:
                auction_end_time = datetime.utcnow() + timedelta(minutes=5)
        else:
            auction_end_time = datetime.utcnow() + timedelta(minutes=5)

        auctions[property_id] = {
            'current_highest_bid': 0,
            'highest_bidder': None,
            'auction_end_time': auction_end_time
        }

    auction = auctions[property_id]
    remaining_time = (auction['auction_end_time'] - datetime.utcnow()).total_seconds()
    if remaining_time < 0:
        remaining_time = 0

    return render_template('bidding_room.html',
                           property=property,
                           images=images,
                           current_highest_bid=auction['current_highest_bid'],
                           highest_bidder=mask_bidder_name(auction['highest_bidder']),
                           remaining_time=remaining_time)

@socketio.on('join_room', namespace='/bidding_room')
def on_join(data):
    property_id = data.get('property_id')
    room = f"property_{property_id}"
    join_room(room)
    emit('status', {'msg': f'{current_user.username} has entered the room.'}, room=room)

@socketio.on('leave_room', namespace='/bidding_room')
def on_leave(data):
    property_id = data.get('property_id')
    room = f"property_{property_id}"
    leave_room(room)
    emit('status', {'msg': f'{current_user.username} has left the room.'}, room=room)

@socketio.on('place_bid', namespace='/bidding_room')
def handle_place_bid(data):
    property_id = data.get('property_id')
    bid_amount = data.get('bid_amount')
    username = current_user.username if current_user.is_authenticated else None

    if property_id not in auctions:
        emit('bid_rejected', {'message': 'Auction not found.'}, room=request.sid)
        return

    auction = auctions[property_id]
    now = datetime.utcnow()

    if now > auction['auction_end_time']:
        emit('bid_rejected', {'message': 'Auction has ended.'}, room=request.sid)
        emit('auction_ended', {'winner': mask_bidder_name(auction['highest_bidder'])}, room=f"property_{property_id}")
        return

    if not bid_amount or not isinstance(bid_amount, (int, float)):
        emit('bid_rejected', {'message': 'Invalid bid amount.'}, room=request.sid)
        return

    if bid_amount < auction['current_highest_bid'] + min_increment:
        emit('bid_rejected', {'message': f'Bid must be at least ₹{min_increment} higher than current bid.'}, room=request.sid)
        return

    # Persist bid to database
    conn = get_db_connection()
    user = conn.execute('SELECT id FROM users WHERE username = ?', (username,)).fetchone()
    if not user:
        emit('bid_rejected', {'message': 'User not found.'}, room=request.sid)
        conn.close()
        return
    user_id = user['id']
    conn.execute('INSERT INTO bids (property_id, user_id, amount, bid_time) VALUES (?, ?, ?, ?)',
                 (property_id, user_id, bid_amount, now))
    conn.commit()
    conn.close()

    auction['current_highest_bid'] = bid_amount
    auction['highest_bidder'] = username

    room = f"property_{property_id}"
    emit('bid_accepted', {
        'current_highest_bid': auction['current_highest_bid'],
        'highest_bidder': mask_bidder_name(auction['highest_bidder'])
    }, room=room)

# Background task to emit timer updates and close auctions
def auction_timer_task():
    import time
    while True:
        now = datetime.utcnow()
        for property_id, auction in list(auctions.items()):
            time_left = (auction['auction_end_time'] - now).total_seconds()
            room = f"property_{property_id}"
            if time_left > 0:
                socketio.emit('timer_update', {'time_left': int(time_left)}, namespace='/bidding_room', room=room)
            else:
                socketio.emit('auction_ended', {'winner': mask_bidder_name(auction['highest_bidder'])}, namespace='/bidding_room', room=room)
                # Optionally remove auction from dict or mark closed
                del auctions[property_id]
        time.sleep(1)

@auction_bp.route('/admin/ongoing_bids')
@login_required
def admin_ongoing_bids():
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))

    conn = get_db_connection()
    # Query ongoing bids grouped by property and user
    ongoing_bids = conn.execute('''
        SELECT b.property_id, p.title, b.user_id, u.username, MAX(b.amount) as max_bid
        FROM bids b
        JOIN properties p ON b.property_id = p.id
        JOIN users u ON b.user_id = u.id
        WHERE p.bidding_active = 1
        GROUP BY b.property_id, b.user_id
        ORDER BY p.title, max_bid DESC
    ''').fetchall()
    conn.close()

    return render_template('admin_ongoing_bids.html', ongoing_bids=ongoing_bids)

@auction_bp.route('/admin/assign_winner', methods=['POST'])
@login_required
def admin_assign_winner():
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))

    property_id = request.form.get('property_id')
    winner_user_id = request.form.get('winner_user_id')

    if not property_id or not winner_user_id:
        flash('Property ID and Winner User ID are required.')
        return redirect(url_for('admin_ongoing_bids'))

    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()
    if not property:
        flash('Property not found.')
        conn.close()
        return redirect(url_for('admin_ongoing_bids'))

    # Update property with winner and stop bidding
    conn.execute('UPDATE properties SET winner_user_id = ?, bidding_active = 0 WHERE id = ?', (winner_user_id, property_id))
    
    # Insert notification for the winning user
    property_title = property['title'] if 'title' in property else 'your bid'
    message = f"Congratulations! You have won the property: {property_title}"
    conn.execute('INSERT INTO notifications (user_id, message) VALUES (?, ?)', (winner_user_id, message))
    
    conn.commit()
    conn.close()

    flash('Winner assigned and bidding ended for the property.')
    return redirect(url_for('auction.admin_ongoing_bids'))
