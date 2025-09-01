import os
import json
from flask import Flask, render_template, send_from_directory, request, redirect, url_for, flash, session
import sqlite3
from werkzeug.security import generate_password_hash, check_password_hash
import logging
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from werkzeug.utils import secure_filename
from auction import auction_bp, socketio

app = Flask(__name__)
app.secret_key = 'your_secret_key_here'  # Needed for flash messages and sessions

DATABASE = 'login.db'
UPLOAD_FOLDER = 'static/image/PROPERTY'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif'}

app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER

login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@app.context_processor
def inject_user():
    from flask_login import current_user
    if current_user.is_authenticated:
        return dict(logged_in=True, username=current_user.username)
    else:
        return dict(logged_in=False, username=None)

class User(UserMixin):
    def __init__(self, id, username, email, password, is_approved=True):
        self.id = id
        self.username = username
        self.email = email
        self.password = password
        self.is_approved = is_approved

    def get_id(self):
        return str(self.id)

def allowed_file(filename):
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def get_db_connection():
    conn = sqlite3.connect(DATABASE)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    conn.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            is_approved BOOLEAN DEFAULT 1
        )
    ''')
    conn.commit()
    conn.close()

# Initialize the database once at app startup
init_db()

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

@login_manager.user_loader
def load_user(user_id):
    conn = get_db_connection()
    user_row = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    conn.close()
    if user_row:
        return User(user_row['id'], user_row['username'], user_row['email'], user_row['password'], user_row['is_approved'])
    return None

@app.route('/')
def home():
    if current_user.is_authenticated:
        return render_template('index.html', logged_in=True, username=current_user.username)
    return render_template('index.html', logged_in=False)

@app.route('/profile')
@login_required
def profile():
    user_id = current_user.id
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    # Fetch approved bids excluding sold properties
    approved_bids = conn.execute('''
        SELECT p.id, p.title
        FROM bid_applications ba
        JOIN properties p ON ba.property_id = p.id
        WHERE ba.user_id = ? AND ba.is_approved = 1
        AND NOT (p.bidding_active = 0 AND p.winner_user_id IS NOT NULL)
    ''', (user_id,)).fetchall()
    # Fetch properties won by the user
    won_properties = conn.execute('''
        SELECT id, title
        FROM properties
        WHERE winner_user_id = ?
    ''', (user_id,)).fetchall()
    conn.close()
    if user is None:
        flash('User not found.')
        return redirect(url_for('login'))
    return render_template('profile.html', user=user, approved_bids=approved_bids, won_properties=won_properties)

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        try:
            conn = get_db_connection()
            user_row = conn.execute('SELECT * FROM users WHERE username = ?', (username,)).fetchone()
            conn.close()
            if user_row and check_password_hash(user_row['password'], password):
                user = User(user_row['id'], user_row['username'], user_row['email'], user_row['password'], user_row['is_approved'])
                login_user(user)
                logger.info(f"User {username} logged in successfully.")
                return redirect(url_for('home'))
            else:
                flash('Invalid username or password')
                logger.warning(f"Failed login attempt for username: {username}")
                return render_template('login.html')
        except Exception as e:
            logger.error(f"Error during login: {str(e)}")
            flash('An error occurred during login. Please try again.')
            return render_template('login.html')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    flash('You have been logged out.')
    return redirect(url_for('home'))

import re

@app.route('/signup', methods=['GET', 'POST'])
def signup():
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        confirm_password = request.form.get('confirm_password')

        # Server-side validation
        if not username or not email or not password or not confirm_password:
            flash('All fields are required.')
            return render_template('signup.html')

        # Email format validation
        email_regex = r'^[\w\.-]+@[\w\.-]+\.\w+$'
        if not re.match(email_regex, email):
            flash('Invalid email address.')
            return render_template('signup.html')

        if password != confirm_password:
            flash('Passwords do not match.')
            return render_template('signup.html')

        hashed_password = generate_password_hash(password, method='pbkdf2:sha256')

        try:
            logger.info(f"Attempting to insert user: {username}, {email}")
            conn = get_db_connection()
            conn.execute('INSERT INTO users (username, email, password, is_approved) VALUES (?, ?, ?, ?)',
                         (username, email, hashed_password, True))
            conn.commit()
            conn.close()
            logger.info("User inserted successfully")
            flash('Signup successful! Please log in.')
            return redirect(url_for('login'))
        except sqlite3.IntegrityError:
            flash('Username or email already exists.')
            logger.warning(f"Signup failed: Username or email already exists for {username}, {email}")
            return render_template('signup.html')
        except Exception as e:
            logger.error(f"Signup error: {e}")
            flash('An error occurred during signup. Please try again.')
            return render_template('signup.html')

    return render_template('signup.html')

@app.route('/about')
def about():
    if current_user.is_authenticated:
        return render_template('about/about.html', logged_in=True, username=current_user.username)
    return render_template('about/about.html', logged_in=False)

@app.route('/terms')
def terms():
    return render_template('Terms/Terms.html')

@app.route('/career')
def career():
    return render_template('Career/career.html')
    

@app.route('/contact')
def contact():
    return render_template('context/context.html')

@app.route('/sellers')
def sellers():
    return render_template('seller/seller.html')

@app.route('/termsofservice')
def termsofservice():
    return render_template('term/term.html')

@app.route('/copyrightpolicy')
def copyrightpolicy():
    return render_template('copyright/copy.html')

@app.route('/privacy')
def privacy():
    return "Privacy and Cookie Policy page placeholder. Please create a privacy.html template."

@app.route('/profile')
@login_required
def profile_view():
    user_id = current_user.id
    conn = get_db_connection()
    user = conn.execute('SELECT * FROM users WHERE id = ?', (user_id,)).fetchone()
    approved_bids = conn.execute('''
        SELECT p.id, p.title
        FROM bid_applications ba
        JOIN properties p ON ba.property_id = p.id
        WHERE ba.user_id = ? AND ba.is_approved = 1
    ''', (user_id,)).fetchall()
    conn.close()
    if user is None:
        flash('User not found.')
        return redirect(url_for('login'))
    return render_template('profile.html', user=user, approved_bids=approved_bids)

from flask import jsonify

# Register auction blueprint
app.register_blueprint(auction_bp)

# Route to list all upcoming auctions
@app.route('/auctions')
@login_required
def auctions():
    import json
    conn = get_db_connection()
    user_id = current_user.id
    # Exclude sold properties (bidding_active=0 and winner_user_id is not null)
    properties = conn.execute('''
        SELECT * FROM properties
        WHERE auction_date >= date("now")
        AND NOT (bidding_active = 0 AND winner_user_id IS NOT NULL)
        ORDER BY auction_date
    ''').fetchall()
    approved_bids = conn.execute('SELECT property_id FROM bid_applications WHERE user_id = ? AND is_approved = 1', (user_id,)).fetchall()
    approved_property_ids = {row['property_id'] for row in approved_bids}
    # Parse images JSON string into list for each property
    properties_list = []
    for prop in properties:
        prop_dict = dict(prop)
        if prop_dict.get('images'):
            try:
                prop_dict['images'] = json.loads(prop_dict['images'])
            except Exception:
                prop_dict['images'] = []
        else:
            prop_dict['images'] = []
        # Add flag if user has approved bid for this property
        prop_dict['user_has_approved_bid'] = prop_dict['id'] in approved_property_ids
        properties_list.append(prop_dict)
    conn.close()
    return render_template('auctions.html', properties=properties_list)

# Route for property detail page
@app.route('/property/<int:property_id>')
@login_required
def property_detail(property_id):
    import json
    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()
    conn.close()
    if property is None:
        flash('Property not found.')
        return redirect(url_for('auctions'))
    # Prevent access if property is sold and user is not admin
    if property['bidding_active'] == 0 and property['winner_user_id'] is not None and current_user.username != 'admin':
        flash('This property has been sold and is no longer available.')
        return redirect(url_for('auctions'))
    # Parse images JSON string into list
    images = []
    if property['images']:
        try:
            images = json.loads(property['images'])
        except Exception as e:
            images = []
    return render_template('property_detail.html', property=property, images=images)

# Route to handle bid application form submission
@app.route('/apply_bid', methods=['POST'])
@login_required
def apply_bid():
    property_id = request.form.get('property_id')
    name = request.form.get('name')
    email = request.form.get('email')
    phone = request.form.get('phone')
    pan_number = request.form.get('pan_number')
    message = request.form.get('message')
    user_id = current_user.id

    conn = get_db_connection()
    conn.execute('''
        INSERT INTO bid_applications (property_id, user_id, name, email, phone, pan_number, message, is_approved)
        VALUES (?, ?, ?, ?, ?, ?, ?, 0)
    ''', (property_id, user_id, name, email, phone, pan_number, message))
    conn.commit()
    conn.close()
    flash('Your bid application has been submitted and is pending approval.')
    return redirect(url_for('property_detail', property_id=property_id))

# Admin panel route
@app.route('/admin')
@login_required
def admin_panel():
    print(f"DEBUG: current_user.username = {current_user.username}")
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))
    conn = get_db_connection()
    applications_raw = conn.execute('''
        SELECT ba.id, ba.name, ba.email, ba.phone, ba.pan_number, ba.message, ba.is_approved,
               p.id as property_id, p.title AS property_title, u.username AS username
        FROM bid_applications ba
        JOIN properties p ON ba.property_id = p.id
        JOIN users u ON ba.user_id = u.id
    ''').fetchall()
    properties_raw = conn.execute('SELECT * FROM properties ORDER BY auction_date DESC').fetchall()
    users = conn.execute('SELECT * FROM users ORDER BY username').fetchall()
    conn.close()
    # Group applications by property_id
    applications = {}
    for app in applications_raw:
        prop_id = app['property_id']
        if prop_id not in applications:
            applications[prop_id] = {
                'property_title': app['property_title'],
                'applications': []
            }
        applications[prop_id]['applications'].append(app)
    # Add sold flag to properties where bidding_active=0 and winner_user_id is not null
    properties = []
    for prop in properties_raw:
        prop_dict = dict(prop)
        prop_dict['sold'] = (prop_dict.get('bidding_active') == 0 and prop_dict.get('winner_user_id') is not None)
        properties.append(prop_dict)
    return render_template('admin_panel.html', applications=applications, properties=properties, users=users)

@app.route('/admin/users')
@login_required
def admin_users():
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))
    conn = get_db_connection()
    users = conn.execute('SELECT * FROM users ORDER BY username').fetchall()
    conn.close()
    return render_template('users.html', users=users)

@app.route('/delete_property/<int:property_id>', methods=['POST'])
@login_required
def delete_property(property_id):
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))

    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()

    if not property:
        flash('Property not found.')
        conn.close()
        return redirect(url_for('admin_panel'))

    conn.execute('DELETE FROM properties WHERE id = ?', (property_id,))
    conn.commit()
    conn.close()
    flash('Property deleted successfully.')
    return redirect(url_for('admin_panel'))

@app.route('/edit_property/<int:property_id>', methods=['GET', 'POST'])
@login_required
def edit_property(property_id):
    import json
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))

    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()

    if not property:
        flash('Property not found.')
        conn.close()
        return redirect(url_for('admin_panel'))

    if request.method == 'POST':
        title = request.form.get('title')
        description = request.form.get('description')
        location = request.form.get('location')
        base_price = request.form.get('base_price')
        auction_date = request.form.get('auction_date')
        amenities = request.form.get('amenities')
        contact_info = request.form.get('contact_info')
        images = request.files.getlist('images')

        if not (title and description and location and base_price and auction_date):
            flash('All fields except images are required.')
            return redirect(url_for('edit_property', property_id=property_id))

        saved_filenames = []
        if images and images[0].filename != '':
            for image in images:
                if image and allowed_file(image.filename):
                    filename = secure_filename(image.filename)
                    save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
                    image.save(save_path)
                    saved_filenames.append(filename)
                else:
                    flash('Invalid image file.')
                    return redirect(url_for('edit_property', property_id=property_id))
            images_json = json.dumps(saved_filenames)
        else:
            images_json = property['images']

        conn.execute('''
            UPDATE properties
            SET title = ?, description = ?, location = ?, base_price = ?, auction_date = ?, amenities = ?, contact_info = ?, images = ?
            WHERE id = ?
        ''', (title, description, location, float(base_price), auction_date, amenities, contact_info, images_json, property_id))
        conn.commit()
        conn.close()
        flash('Property updated successfully.')
        return redirect(url_for('admin_panel'))

    # Parse images JSON string into list for template
    images = []
    if property['images']:
        try:
            images = json.loads(property['images'])
        except Exception as e:
            images = []

    conn.close()
    return render_template('edit_property.html', property=property, images=images)

# New route to handle property upload by admin
@app.route('/upload_property', methods=['POST'])
@login_required
def upload_property():
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))

    title = request.form.get('title')
    description = request.form.get('description')
    location = request.form.get('location')
    base_price = request.form.get('base_price')
    auction_date = request.form.get('auction_date')
    amenities = request.form.get('amenities')
    contact_info = request.form.get('contact_info')
    images = request.files.getlist('images')

    if not (title and description and location and base_price and auction_date and images):
        flash('All fields are required.')
        return redirect(url_for('auctions'))

    saved_filenames = []
    for image in images:
        if image and allowed_file(image.filename):
            filename = secure_filename(image.filename)
            save_path = os.path.join(app.config['UPLOAD_FOLDER'], filename)
            image.save(save_path)
            saved_filenames.append(filename)
        else:
            flash('Invalid image file.')
            return redirect(url_for('auctions'))

    images_json = json.dumps(saved_filenames)

    conn = get_db_connection()
    conn.execute('''
        INSERT INTO properties (title, description, location, base_price, auction_date, amenities, contact_info, images)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (title, description, location, float(base_price), auction_date, amenities, contact_info, images_json))
    conn.commit()
    conn.close()

    flash('Property uploaded successfully.')
    return redirect(url_for('auctions'))

# Route to approve bid application
@app.route('/approve_bid/<int:application_id>', methods=['POST'])
@login_required
def approve_bid(application_id):
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))
    conn = get_db_connection()
    conn.execute('UPDATE bid_applications SET is_approved = 1 WHERE id = ?', (application_id,))
    conn.commit()
    conn.close()
    flash('Bid application approved.')
    return redirect(url_for('admin_panel'))

# Route to start bidding on a property
@app.route('/start_bidding/<int:property_id>', methods=['POST'])
@login_required
def start_bidding(property_id):
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))
    auction_end_time = request.form.get('auction_end_time')
    conn = get_db_connection()
    if auction_end_time:
        conn.execute('UPDATE properties SET bidding_active = 1, auction_end_time = ? WHERE id = ?', (auction_end_time, property_id))
    else:
        conn.execute('UPDATE properties SET bidding_active = 1 WHERE id = ?', (property_id,))
    conn.commit()
    conn.close()
    flash('Bidding started for the property.')
    return redirect(url_for('admin_panel'))

# Route to stop bidding on a property
@app.route('/stop_bidding/<int:property_id>', methods=['POST'])
@login_required
def stop_bidding(property_id):
    if not current_user.is_authenticated or current_user.username != 'admin':
        flash('Access denied.')
        return redirect(url_for('home'))
    conn = get_db_connection()
    conn.execute('UPDATE properties SET bidding_active = 0 WHERE id = ?', (property_id,))
    conn.commit()
    conn.close()
    flash('Bidding stopped for the property.')
    return redirect(url_for('admin_panel'))
import threading
from auction.routes import auction_timer_task

@app.route('/auctionpage')
def auctionpage():
    return render_template('Auctions/auc.html')

@app.route('/faq')
def faq():
    return render_template('fq/fq.html')

@app.route('/methodology')
def methodology():
    return render_template('methadology/meth.html')

@app.route('/agent')
def agent():
    return render_template('agent/agent.html')

@app.route('/blog')
def blog():
    return render_template('blog/blog.html')

@app.route('/sold_properties')
def sold_properties():
    return render_template('suc/suc.html')

if __name__ == "__main__":
    socketio.init_app(app)
    # Start auction timer background task in a separate thread
    timer_thread = threading.Thread(target=auction_timer_task)
    timer_thread.daemon = True
    timer_thread.start()
    socketio.run(app, debug=True)

@auction_bp.route('/bidding/<int:property_id>')
@login_required
def bidding(property_id):
    import json
    conn = get_db_connection()
    property = conn.execute('SELECT * FROM properties WHERE id = ?', (property_id,)).fetchone()
    conn.close()
    if property is None:
        flash('Property not found.')
        return redirect(url_for('auctions'))
    images = []
    if property['images']:
        try:
            images = json.loads(property['images'])
        except Exception:
            images = []
    current_highest_bid = 0  # Placeholder, replace with actual logic
    highest_bidder = "No bids yet"  # Placeholder, replace with actual logic
    remaining_time = 300  # Placeholder, replace with actual logic
    return render_template('bidding_room.html', property=property, images=images, current_highest_bid=current_highest_bid, highest_bidder=highest_bidder, remaining_time=remaining_time)
