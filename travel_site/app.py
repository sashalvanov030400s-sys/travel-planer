import os
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file
from flask_sqlalchemy import SQLAlchemy
import folium
from collections import defaultdict
from werkzeug.utils import secure_filename
import math
import json
from datetime import datetime
import uuid

app = Flask(__name__)
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///travel.db'
app.config['SECRET_KEY'] = 'secret-key'
app.config['UPLOAD_FOLDER'] = 'static/uploads'
app.config['MAX_CONTENT_LENGTH'] = 50 * 1024 * 1024

os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'trip_photos'), exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'day_photos'), exist_ok=True)
os.makedirs(os.path.join(app.config['UPLOAD_FOLDER'], 'videos'), exist_ok=True)

db = SQLAlchemy(app)

# ---------- ФИЛЬТР EMOJI ----------
def emoji_filter(rating):
    try:
        rating = int(rating)
        if rating <= 2: return '😞'
        elif rating <= 4: return '😕'
        elif rating <= 6: return '😐'
        elif rating <= 8: return '🙂'
        else: return '😍'
    except:
        return '😐'

app.jinja_env.filters['emoji'] = emoji_filter

# ---------- МОДЕЛИ ----------
class Trip(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(100))
    budget = db.Column(db.Float, default=0.0)
    start_date = db.Column(db.String(50))
    transport = db.Column(db.String(50))
    slug = db.Column(db.String(36), unique=True, nullable=True)
    views = db.Column(db.Integer, default=0)
    days = db.relationship('Day', backref='trip', lazy=True, cascade='all, delete-orphan')
    photos = db.relationship('TripPhoto', backref='trip', lazy=True, cascade='all, delete-orphan')
    packing = db.relationship('TripPacking', backref='trip', lazy=True, cascade='all, delete-orphan')

class Day(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    day_number = db.Column(db.Integer, nullable=False)
    date = db.Column(db.String(50))
    location = db.Column(db.String(200))
    text = db.Column(db.Text)
    photo = db.Column(db.String(300))
    lat = db.Column(db.Float, nullable=True)
    lon = db.Column(db.Float, nullable=True)
    distance = db.Column(db.Float, default=0.0)
    rating = db.Column(db.Integer, default=0)
    tags = db.Column(db.String(500))
    companions = db.Column(db.String(500))
    video = db.Column(db.String(300))
    weather = db.Column(db.String(20))
    views = db.Column(db.Integer, default=0)
    city_id = db.Column(db.Integer, db.ForeignKey('city.id'), nullable=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    day_photos = db.relationship('DayPhoto', backref='day', lazy=True, cascade='all, delete-orphan')
    points = db.relationship('DayPoint', backref='day', lazy=True, cascade='all, delete-orphan', order_by='DayPoint.order')
    histories = db.relationship('DayHistory', backref='day', lazy=True, cascade='all, delete-orphan', order_by='DayHistory.timestamp.desc()')
    comments = db.relationship('Comment', backref='day', lazy=True, cascade='all, delete-orphan')
    likes = db.relationship('Like', backref='day', lazy=True, cascade='all, delete-orphan')
    city = db.relationship('City', backref='days', lazy=True)

class DayPoint(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    name = db.Column(db.String(200))
    order = db.Column(db.Integer)
    point_type = db.Column(db.String(20), default='main')
    day_id = db.Column(db.Integer, db.ForeignKey('day.id'), nullable=False)

class DayHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    field = db.Column(db.String(50), nullable=False)
    old_value = db.Column(db.Text)
    new_value = db.Column(db.Text)
    timestamp = db.Column(db.String(50), default=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    day_id = db.Column(db.Integer, db.ForeignKey('day.id'), nullable=False)

class City(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    country = db.Column(db.String(200))
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    text = db.Column(db.Text, nullable=False)
    author = db.Column(db.String(100), default='Вы')
    parent_id = db.Column(db.Integer, db.ForeignKey('comment.id'), nullable=True)
    timestamp = db.Column(db.String(50), default=datetime.now().strftime('%Y-%m-%d %H:%M:%S'))
    day_id = db.Column(db.Integer, db.ForeignKey('day.id'), nullable=False)
    replies = db.relationship('Comment', backref=db.backref('parent', remote_side=[id]), lazy=True)

class Like(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user = db.Column(db.String(100), default='Вы')
    day_id = db.Column(db.Integer, db.ForeignKey('day.id'), nullable=False)

class Achievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.String(500))
    icon = db.Column(db.String(50))
    category = db.Column(db.String(100))
    target_value = db.Column(db.Integer)
    condition_type = db.Column(db.String(50))

class UserAchievement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    achievement_id = db.Column(db.Integer, db.ForeignKey('achievement.id'), nullable=False)
    progress = db.Column(db.Integer, default=0)
    unlocked = db.Column(db.Integer, default=0)
    unlocked_at = db.Column(db.String(50))
    achievement = db.relationship('Achievement', backref='user_achievements')

class Wishlist(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    lat = db.Column(db.Float, nullable=False)
    lon = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(100))

class TripPhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(300), nullable=False)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)

class DayPhoto(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    filename = db.Column(db.String(300), nullable=False)
    day_id = db.Column(db.Integer, db.ForeignKey('day.id'), nullable=False)

# ---------- МОДЕЛИ ДЛЯ ЧЕК-ЛИСТА ----------
class PackingTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    items = db.relationship('PackingTemplateItem', backref='template', lazy=True, cascade='all, delete-orphan')

class PackingTemplateItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    template_id = db.Column(db.Integer, db.ForeignKey('packing_template.id'), nullable=False)

class TripPacking(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    trip_id = db.Column(db.Integer, db.ForeignKey('trip.id'), nullable=False)
    item_name = db.Column(db.String(200), nullable=False)
    checked = db.Column(db.Integer, default=0)

# ---------- ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ----------
def get_next_order(day):
    max_order = db.session.query(db.func.max(DayPoint.order)).filter(DayPoint.day_id == day.id).scalar()
    return (max_order or 0) + 1

def auto_tag(text):
    if not text: return ''
    keywords = {
        'музей': 'музей', 'пляж': 'пляж', 'гора': 'горы', 'храм': 'храм',
        'парк': 'парк', 'ресторан': 'еда', 'кафе': 'еда', 'море': 'море',
        'озеро': 'озеро', 'замок': 'замок', 'крепость': 'крепость',
        'пешеходная': 'прогулка', 'экскурсия': 'экскурсия', 'природа': 'природа'
    }
    found = set()
    lower = text.lower()
    for word, tag in keywords.items():
        if word in lower:
            found.add(tag)
    return ', '.join(found)

def get_all_tags():
    days = Day.query.all()
    tag_counts = defaultdict(int)
    for day in days:
        if day.tags:
            for tag in day.tags.split(','):
                t = tag.strip()
                if t:
                    tag_counts[t] += 1
    max_count = max(tag_counts.values()) if tag_counts else 1
    tags = []
    for tag, count in tag_counts.items():
        size = 12 + (count / max_count) * 24
        tags.append({'name': tag, 'size': round(size, 1), 'count': count})
    return sorted(tags, key=lambda x: x['count'], reverse=True)

def get_all_tag_names():
    tags = get_all_tags()
    return [t['name'] for t in tags]

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = math.sin(dlat/2)**2 + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2
    c = 2 * math.atan2(math.sqrt(a), math.sqrt(1-a))
    return R * c

def log_change(day, field, old_val, new_val):
    if old_val == new_val:
        return
    history = DayHistory(
        day_id=day.id,
        field=field,
        old_value=str(old_val) if old_val is not None else '',
        new_value=str(new_val) if new_val is not None else '',
        timestamp=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    )
    db.session.add(history)
    db.session.commit()

# ---------- ФУНКЦИИ ДЛЯ ДОСТИЖЕНИЙ ----------
def get_user_stats():
    trips = Trip.query.all()
    days = Day.query.all()
    cities = City.query.all()
    wishlist_items = Wishlist.query.all()
    photos = TripPhoto.query.count() + DayPhoto.query.count()
    videos = sum(1 for d in days if d.video)
    notes = sum(1 for d in days if d.text and len(d.text) > 10)
    ratings = sum(1 for d in days if d.rating > 0)
    points = DayPoint.query.count()
    distance = sum(d.distance or 0 for d in days)
    budget = sum(t.budget or 0 for t in trips)
    tagged_days = sum(1 for d in days if d.tags)
    all_tags = set()
    for d in days:
        if d.tags:
            for t in d.tags.split(','):
                all_tags.add(t.strip())
    unique_tags = len(all_tags)
    companions_days = sum(1 for d in days if d.companions)
    days_with_date = sum(1 for d in days if d.date)
    categories = set(t.category for t in trips if t.category)
    active_trips = sum(1 for t in trips if t.start_date and t.start_date > datetime.now().strftime('%Y-%m-%d'))
    eco = 0; gourmet = 0; cultural = 0; religious = 0; natural = 0; sea = 0; mountain = 0
    for d in days:
        if d.tags:
            tags_lower = d.tags.lower()
            if 'парк' in tags_lower or 'заповедник' in tags_lower: eco += 1
            if 'ресторан' in tags_lower or 'кафе' in tags_lower: gourmet += 1
            if 'музей' in tags_lower: cultural += 1
            if 'храм' in tags_lower or 'церковь' in tags_lower: religious += 1
            if 'природа' in tags_lower or 'лес' in tags_lower or 'озеро' in tags_lower: natural += 1
            if 'море' in tags_lower or 'пляж' in tags_lower: sea += 1
            if 'горы' in tags_lower: mountain += 1
    has_long_note = any(d.text and len(d.text) > 500 for d in days)
    has_long_note_1000 = any(d.text and len(d.text) > 1000 for d in days)
    has_romantic = any(d.text and ('любовь' in d.text.lower() or 'счастье' in d.text.lower()) for d in days)
    has_extreme = any(p.name and ('экстрим' in p.name.lower() or 'опасно' in p.name.lower()) for p in DayPoint.query.all())
    all_fields_days = sum(1 for d in days if d.date and d.location and d.text and d.photo and d.lat and d.lon and d.rating and d.tags)
    perfect_trip = False; long_trip_distance = False; many_days_trip = False
    planning_master = False; future_planner = False; all_days_have_date = False
    multiple_categories_3 = len(categories) >= 3; multiple_categories_5 = len(categories) >= 5
    active_trips_3 = active_trips >= 3
    for trip in trips:
        days_in_trip = trip.days
        if len(days_in_trip) >= 10 and all(d.lat and d.lon and d.photo for d in days_in_trip):
            perfect_trip = True
        if sum(d.distance or 0 for d in days_in_trip) > 1000:
            long_trip_distance = True
        if len(days_in_trip) >= 20:
            many_days_trip = True
        if trip.start_date and trip.start_date > datetime.now().strftime('%Y-%m-%d'):
            future_planner = True
        if trip.start_date:
            planning_master = sum(1 for t in trips if t.start_date) >= 5
        if days_in_trip and all(d.date for d in days_in_trip):
            all_days_have_date = True
    return {
        'trips_count': len(trips),
        'days_count': len(days),
        'cities_count': len(cities),
        'photos_count': photos,
        'videos_count': videos,
        'notes_count': notes,
        'ratings_count': ratings,
        'points_count': points,
        'distance_km': round(distance, 1),
        'budget': round(budget, 2),
        'tagged_days_count': tagged_days,
        'unique_tags_count': unique_tags,
        'companions_days_count': companions_days,
        'wishlist_count': len(wishlist_items),
        'days_with_date_count': days_with_date,
        'categories_count': len(categories),
        'active_trips_count': active_trips,
        'eco': eco, 'gourmet': gourmet, 'cultural': cultural,
        'religious': religious, 'natural': natural, 'sea': sea, 'mountain': mountain,
        'has_long_note': has_long_note,
        'has_long_note_1000': has_long_note_1000,
        'has_romantic': has_romantic,
        'has_extreme': has_extreme,
        'all_fields_days': all_fields_days,
        'perfect_trip': perfect_trip,
        'long_trip_distance': long_trip_distance,
        'many_days_trip': many_days_trip,
        'planning_master': planning_master,
        'future_planner': future_planner,
        'all_days_have_date': all_days_have_date,
        'multiple_categories_3': multiple_categories_3,
        'multiple_categories_5': multiple_categories_5,
        'active_trips_3': active_trips_3
    }

def check_achievements():
    stats = get_user_stats()
    achievements = Achievement.query.all()
    for ach in achievements:
        user_ach = UserAchievement.query.filter_by(achievement_id=ach.id).first()
        if not user_ach:
            user_ach = UserAchievement(achievement_id=ach.id, progress=0, unlocked=0)
            db.session.add(user_ach)
            db.session.commit()
        progress = 0
        unlocked = False
        condition = ach.condition_type
        target = ach.target_value or 1
        if condition == 'cities_count':
            progress = stats['cities_count']; unlocked = progress >= target
        elif condition == 'trips_count':
            progress = stats['trips_count']; unlocked = progress >= target
        elif condition == 'days_count':
            progress = stats['days_count']; unlocked = progress >= target
        elif condition == 'photos_count':
            progress = stats['photos_count']; unlocked = progress >= target
        elif condition == 'videos_count':
            progress = stats['videos_count']; unlocked = progress >= target
        elif condition == 'notes_count':
            progress = stats['notes_count']; unlocked = progress >= target
        elif condition == 'ratings_count':
            progress = stats['ratings_count']; unlocked = progress >= target
        elif condition == 'points_count':
            progress = stats['points_count']; unlocked = progress >= target
        elif condition == 'distance_km':
            progress = int(stats['distance_km']); unlocked = progress >= target
        elif condition == 'budget_less':
            progress = int(stats['budget']); unlocked = progress < target
        elif condition == 'budget_between':
            progress = int(stats['budget']); unlocked = progress >= 10000 and progress <= target
        elif condition == 'budget_greater':
            progress = int(stats['budget']); unlocked = progress > target
        elif condition == 'tagged_days_count':
            progress = stats['tagged_days_count']; unlocked = progress >= target
        elif condition == 'unique_tags_count':
            progress = stats['unique_tags_count']; unlocked = progress >= target
        elif condition == 'companions_days_count':
            progress = stats['companions_days_count']; unlocked = progress >= target
        elif condition == 'wishlist_count':
            progress = stats['wishlist_count']; unlocked = progress >= target
        elif condition == 'all_achievements':
            total = Achievement.query.count()
            unlocked_count = UserAchievement.query.filter_by(unlocked=1).count()
            progress = unlocked_count
            unlocked = progress >= total
        elif condition == 'all_fields_filled':
            progress = stats['all_fields_days']; unlocked = progress >= 1
        elif condition == 'perfect_trip':
            progress = 1 if stats['perfect_trip'] else 0; unlocked = stats['perfect_trip']
        elif condition == 'long_trip_distance':
            progress = 1 if stats['long_trip_distance'] else 0; unlocked = stats['long_trip_distance']
        elif condition == 'many_days_trip':
            progress = 1 if stats['many_days_trip'] else 0; unlocked = stats['many_days_trip']
        elif condition == 'planning_master':
            progress = stats['planning_master']; unlocked = progress >= 5
        elif condition == 'weather_forecaster':
            progress = sum(1 for d in Day.query.all() if d.weather); unlocked = progress >= 10
        elif condition == 'video_blogger':
            progress = sum(1 for d in Day.query.all() if d.video); unlocked = progress >= 3
        elif condition == 'long_note':
            progress = 1 if stats['has_long_note'] else 0; unlocked = stats['has_long_note']
        elif condition == 'long_note_1000':
            progress = 1 if stats['has_long_note_1000'] else 0; unlocked = stats['has_long_note_1000']
        elif condition == 'romantic':
            progress = 1 if stats['has_romantic'] else 0; unlocked = stats['has_romantic']
        elif condition == 'extreme_point':
            progress = 1 if stats['has_extreme'] else 0; unlocked = stats['has_extreme']
        elif condition == 'future_planner':
            progress = 1 if stats['future_planner'] else 0; unlocked = stats['future_planner']
        elif condition == 'all_days_have_date':
            progress = 1 if stats['all_days_have_date'] else 0; unlocked = stats['all_days_have_date']
        elif condition == 'multiple_categories_3':
            progress = 1 if stats['multiple_categories_3'] else 0; unlocked = stats['multiple_categories_3']
        elif condition == 'multiple_categories_5':
            progress = 1 if stats['multiple_categories_5'] else 0; unlocked = stats['multiple_categories_5']
        elif condition == 'active_trips_3':
            progress = 1 if stats['active_trips_3'] else 0; unlocked = stats['active_trips_3']
        elif condition == 'eco_tourist':
            progress = stats['eco']; unlocked = progress >= 5
        elif condition == 'gourmet':
            progress = stats['gourmet']; unlocked = progress >= 10
        elif condition == 'cultural':
            progress = stats['cultural']; unlocked = progress >= 5
        elif condition == 'religious':
            progress = stats['religious']; unlocked = progress >= 3
        elif condition == 'natural':
            progress = stats['natural']; unlocked = progress >= 5
        elif condition == 'urban':
            progress = stats['cities_count']; unlocked = progress >= 10
        elif condition == 'sea':
            progress = stats['sea']; unlocked = progress >= 5
        elif condition == 'mountain':
            progress = stats['mountain']; unlocked = progress >= 5
        elif condition == 'night_owl':
            progress = 0; unlocked = False
        elif condition == 'history_viewer':
            progress = 0; unlocked = False
        elif condition == 'sharer':
            progress = 0; unlocked = False
        elif condition == 'pdf_exporter':
            progress = 0; unlocked = False
        elif condition == 'manual':
            progress = 0; unlocked = False
        user_ach.progress = progress
        if unlocked and not user_ach.unlocked:
            user_ach.unlocked = 1
            user_ach.unlocked_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        db.session.commit()

# ---------- МАРШРУТЫ ----------
@app.route('/')
def index():
    trips = Trip.query.all()
    grouped = defaultdict(list)
    for trip in trips:
        category = trip.category or 'Без категории'
        grouped[category].append(trip)
    grouped_items = sorted(grouped.items())
    return render_template('index.html', grouped_items=grouped_items, trips=trips)

@app.route('/add_trip', methods=['POST'])
def add_trip():
    title = request.form.get('title')
    category = request.form.get('category')
    if title:
        trip = Trip(title=title, category=category)
        db.session.add(trip)
        db.session.commit()
        check_achievements()
    return redirect(url_for('index'))

@app.route('/trip/<int:trip_id>', methods=['GET', 'POST'])
def trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if request.method == 'POST':
        trip.budget = float(request.form.get('budget', 0.0))
        trip.start_date = request.form.get('start_date')
        trip.transport = request.form.get('transport')
        db.session.commit()
        check_achievements()
        return redirect(url_for('trip', trip_id=trip_id))
    trip.views += 1
    db.session.commit()
    sorted_days = sorted(trip.days, key=lambda d: d.date or '9999-99-99')
    tag_filter = request.args.get('tag')
    if tag_filter:
        sorted_days = [d for d in sorted_days if tag_filter.lower() in (d.tags or '').lower()]
    return render_template('trip.html', trip=trip, sorted_days=sorted_days, tag_filter=tag_filter)

@app.route('/trip/<int:trip_id>/pdf')
def trip_pdf(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    sorted_days = sorted(trip.days, key=lambda d: d.date or '9999-99-99')
    return render_template('trip_pdf.html', trip=trip, sorted_days=sorted_days)

@app.route('/trip/<int:trip_id>/share', methods=['POST'])
def generate_share_link(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if not trip.slug:
        trip.slug = str(uuid.uuid4())
        db.session.commit()
        ach = Achievement.query.filter_by(condition_type='sharer').first()
        if ach:
            ua = UserAchievement.query.filter_by(achievement_id=ach.id).first()
            if ua and not ua.unlocked:
                ua.unlocked = 1
                ua.unlocked_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                db.session.commit()
    return jsonify({'slug': trip.slug})

@app.route('/share/<slug>')
def shared_trip(slug):
    trip = Trip.query.filter_by(slug=slug).first_or_404()
    sorted_days = sorted(trip.days, key=lambda d: d.date or '9999-99-99')
    return render_template('share.html', trip=trip, sorted_days=sorted_days)

@app.route('/upload_trip_photo/<int:trip_id>', methods=['POST'])
def upload_trip_photo(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if 'photo' not in request.files:
        return redirect(url_for('trip', trip_id=trip_id))
    file = request.files['photo']
    if file.filename == '':
        return redirect(url_for('trip', trip_id=trip_id))
    if file:
        filename = secure_filename(file.filename)
        unique_name = f"trip_{trip_id}_{filename}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], 'trip_photos', unique_name))
        new_photo = TripPhoto(filename=unique_name, trip_id=trip_id)
        db.session.add(new_photo)
        db.session.commit()
        check_achievements()
    return redirect(url_for('trip', trip_id=trip_id))

@app.route('/delete_trip_photo/<int:photo_id>', methods=['POST'])
def delete_trip_photo(photo_id):
    photo = TripPhoto.query.get_or_404(photo_id)
    trip_id = photo.trip_id
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], 'trip_photos', photo.filename)
    if os.path.exists(file_path):
        os.remove(file_path)
    db.session.delete(photo)
    db.session.commit()
    return redirect(url_for('trip', trip_id=trip_id))

@app.route('/upload_day_video/<int:day_id>', methods=['POST'])
def upload_day_video(day_id):
    day = Day.query.get_or_404(day_id)
    if 'video' not in request.files:
        return redirect(url_for('day', day_id=day_id))
    file = request.files['video']
    if file.filename == '':
        return redirect(url_for('day', day_id=day_id))
    if file:
        filename = secure_filename(file.filename)
        unique_name = f"day_{day_id}_{filename}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], 'videos', unique_name))
        old = day.video
        day.video = unique_name
        db.session.commit()
        if old:
            log_change(day, 'video', old, unique_name)
        check_achievements()
    return redirect(url_for('day', day_id=day_id))

@app.route('/upload_day_photo/<int:day_id>', methods=['POST'])
def upload_day_photo(day_id):
    day = Day.query.get_or_404(day_id)
    if 'photo' not in request.files:
        return redirect(url_for('day', day_id=day_id))
    file = request.files['photo']
    if file.filename == '':
        return redirect(url_for('day', day_id=day_id))
    if file:
        filename = secure_filename(file.filename)
        unique_name = f"day_{day_id}_{filename}"
        file.save(os.path.join(app.config['UPLOAD_FOLDER'], 'day_photos', unique_name))
        new_photo = DayPhoto(filename=unique_name, day_id=day_id)
        db.session.add(new_photo)
        db.session.commit()
        check_achievements()
    return redirect(url_for('day', day_id=day_id))

@app.route('/delete_day_photo/<int:photo_id>', methods=['POST'])
def delete_day_photo(photo_id):
    photo = DayPhoto.query.get_or_404(photo_id)
    day_id = photo.day_id
    file_path = os.path.join(app.config['UPLOAD_FOLDER'], 'day_photos', photo.filename)
    if os.path.exists(file_path):
        os.remove(file_path)
    db.session.delete(photo)
    db.session.commit()
    return redirect(url_for('day', day_id=day_id))

@app.route('/add_day_point/<int:day_id>', methods=['POST'])
def add_day_point(day_id):
    day = Day.query.get_or_404(day_id)
    lat = request.form.get('lat')
    lon = request.form.get('lon')
    name = request.form.get('name')
    ptype = request.form.get('point_type', 'main')
    if lat and lon:
        try:
            lat = float(lat)
            lon = float(lon)
            point = DayPoint(
                lat=lat,
                lon=lon,
                name=name or '',
                point_type=ptype,
                order=get_next_order(day),
                day_id=day_id
            )
            db.session.add(point)
            db.session.commit()
            check_achievements()
        except ValueError:
            pass
    return redirect(url_for('day', day_id=day_id))

@app.route('/delete_day_point/<int:point_id>', methods=['POST'])
def delete_day_point(point_id):
    point = DayPoint.query.get_or_404(point_id)
    day_id = point.day_id
    db.session.delete(point)
    db.session.commit()
    return redirect(url_for('day', day_id=day_id))

@app.route('/edit_day_point/<int:point_id>', methods=['GET', 'POST'])
def edit_day_point(point_id):
    point = DayPoint.query.get_or_404(point_id)
    if request.method == 'POST':
        old_name = point.name
        old_lat = point.lat
        old_lon = point.lon
        old_type = point.point_type
        point.name = request.form.get('name')
        point.lat = float(request.form.get('lat'))
        point.lon = float(request.form.get('lon'))
        point.point_type = request.form.get('point_type')
        db.session.commit()
        if old_name != point.name:
            log_change(point.day, 'point_name', old_name, point.name)
        if old_lat != point.lat or old_lon != point.lon:
            log_change(point.day, 'point_coords', f"{old_lat},{old_lon}", f"{point.lat},{point.lon}")
        if old_type != point.point_type:
            log_change(point.day, 'point_type', old_type, point.point_type)
        check_achievements()
        return redirect(url_for('day', day_id=point.day_id))
    return render_template('edit_point.html', point=point)

@app.route('/add_day/<int:trip_id>', methods=['POST'])
def add_day(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    day_number = len(trip.days) + 1
    new_day = Day(day_number=day_number, trip_id=trip_id)
    db.session.add(new_day)
    db.session.commit()
    check_achievements()
    return redirect(url_for('trip', trip_id=trip_id))

@app.route('/day/<int:day_id>', methods=['GET', 'POST'])
def day(day_id):
    day = Day.query.get_or_404(day_id)
    day.views += 1
    db.session.commit()
    if request.method == 'POST':
        old_date = day.date
        old_location = day.location
        old_text = day.text
        old_distance = day.distance
        old_rating = day.rating
        old_tags = day.tags
        old_companions = day.companions
        old_weather = day.weather
        old_lat = day.lat
        old_lon = day.lon
        old_city_id = day.city_id

        day.date = request.form.get('date')
        day.location = request.form.get('location')
        day.text = request.form.get('text')
        day.distance = float(request.form.get('distance', 0.0))
        day.rating = int(request.form.get('rating', 0))
        day.tags = request.form.get('tags')
        day.companions = request.form.get('companions')
        day.weather = request.form.get('weather')
        lat_str = request.form.get('lat')
        lon_str = request.form.get('lon')
        day.lat = float(lat_str) if lat_str and lat_str.strip() else None
        day.lon = float(lon_str) if lon_str and lon_str.strip() else None

        city_id = request.form.get('city_id')
        if city_id and city_id.isdigit():
            day.city_id = int(city_id)
        else:
            city_name = request.form.get('new_city_name')
            if city_name and day.lat and day.lon:
                existing = City.query.filter_by(name=city_name.strip()).first()
                if existing:
                    day.city_id = existing.id
                else:
                    new_city = City(name=city_name.strip(), lat=day.lat, lon=day.lon)
                    db.session.add(new_city)
                    db.session.commit()
                    day.city_id = new_city.id
            else:
                day.city_id = None

        if not day.tags and day.text:
            auto_tags = auto_tag(day.text)
            if auto_tags:
                day.tags = auto_tags

        if 'photo' in request.files:
            file = request.files['photo']
            if file.filename:
                filename = f"{day.trip_id}_{day.day_number}_{file.filename}"
                file.save(os.path.join(app.config['UPLOAD_FOLDER'], filename))
                old_photo = day.photo
                day.photo = filename
                if old_photo:
                    log_change(day, 'photo', old_photo, filename)

        db.session.commit()

        if old_date != day.date: log_change(day, 'date', old_date, day.date)
        if old_location != day.location: log_change(day, 'location', old_location, day.location)
        if old_text != day.text: log_change(day, 'text', old_text, day.text)
        if old_distance != day.distance: log_change(day, 'distance', old_distance, day.distance)
        if old_rating != day.rating: log_change(day, 'rating', old_rating, day.rating)
        if old_tags != day.tags: log_change(day, 'tags', old_tags, day.tags)
        if old_companions != day.companions: log_change(day, 'companions', old_companions, day.companions)
        if old_weather != day.weather: log_change(day, 'weather', old_weather, day.weather)
        if old_lat != day.lat or old_lon != day.lon:
            log_change(day, 'coords', f"{old_lat},{old_lon}", f"{day.lat},{day.lon}")
        if old_city_id != day.city_id:
            log_change(day, 'city', old_city_id, day.city_id)

        check_achievements()
        return redirect(url_for('day', day_id=day_id))
    cities = City.query.order_by(City.name).all()
    likes_count = Like.query.filter_by(day_id=day.id).count()
    comments = Comment.query.filter_by(day_id=day.id, parent_id=None).order_by(Comment.timestamp.desc()).all()
    return render_template('day.html', day=day, cities=cities, likes_count=likes_count, comments=comments)

@app.route('/day/<int:day_id>/like', methods=['POST'])
def like_day(day_id):
    day = Day.query.get_or_404(day_id)
    existing = Like.query.filter_by(day_id=day.id, user='Вы').first()
    if existing:
        db.session.delete(existing)
        db.session.commit()
        return jsonify({'likes': Like.query.filter_by(day_id=day.id).count(), 'liked': False})
    else:
        like = Like(day_id=day.id, user='Вы')
        db.session.add(like)
        db.session.commit()
        return jsonify({'likes': Like.query.filter_by(day_id=day.id).count(), 'liked': True})

@app.route('/day/<int:day_id>/comment', methods=['POST'])
def add_comment(day_id):
    day = Day.query.get_or_404(day_id)
    text = request.form.get('text')
    parent_id = request.form.get('parent_id')
    if text:
        comment = Comment(text=text, day_id=day.id, parent_id=int(parent_id) if parent_id else None)
        db.session.add(comment)
        db.session.commit()
    return redirect(url_for('day', day_id=day_id))

@app.route('/day/<int:day_id>/history')
def day_history(day_id):
    day = Day.query.get_or_404(day_id)
    ach = Achievement.query.filter_by(condition_type='history_viewer').first()
    if ach:
        ua = UserAchievement.query.filter_by(achievement_id=ach.id).first()
        if ua and not ua.unlocked:
            ua.unlocked = 1
            ua.unlocked_at = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            db.session.commit()
    return render_template('day_history.html', day=day)

@app.route('/delete_trip/<int:trip_id>', methods=['POST'])
def delete_trip(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    db.session.delete(trip)
    db.session.commit()
    check_achievements()
    return redirect(url_for('index'))

@app.route('/delete_day/<int:day_id>', methods=['POST'])
def delete_day(day_id):
    day = Day.query.get_or_404(day_id)
    trip_id = day.trip_id
    db.session.delete(day)
    db.session.commit()
    check_achievements()
    return redirect(url_for('trip', trip_id=trip_id))

@app.route('/timeline/<int:trip_id>')
def timeline(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    days = sorted(trip.days, key=lambda d: d.date or '1900-01-01')
    return render_template('timeline.html', trip=trip, days=days)

@app.route('/cities')
def cities_page():
    cities = City.query.all()
    countries = defaultdict(list)
    for city in cities:
        country = city.country or 'Неизвестная страна'
        countries[country].append(city)
    return render_template('cities.html', countries=countries, cities=cities)

@app.route('/achievements')
def achievements_page():
    check_achievements()
    achievements = Achievement.query.all()
    user_achs = {ua.achievement_id: ua for ua in UserAchievement.query.all()}
    return render_template('achievements.html', achievements=achievements, user_achs=user_achs)

@app.route('/api/achievements_summary')
def achievements_summary():
    check_achievements()
    total = Achievement.query.count()
    unlocked = UserAchievement.query.filter_by(unlocked=1).count()
    last_unlocked = UserAchievement.query.filter_by(unlocked=1).order_by(UserAchievement.unlocked_at.desc()).limit(3).all()
    recent = []
    for ua in last_unlocked:
        ach = Achievement.query.get(ua.achievement_id)
        if ach:
            recent.append({'name': ach.name, 'icon': ach.icon})
    return jsonify({
        'total': total,
        'unlocked': unlocked,
        'progress': round((unlocked / total) * 100, 1) if total else 0,
        'recent': recent
    })

@app.route('/worldmap')
def worldmap():
    cities = City.query.all()
    days = Day.query.filter(Day.lat.isnot(None), Day.lon.isnot(None)).all()
    city_points = []
    for city in cities:
        city_points.append({
            'id': city.id,
            'name': city.name,
            'country': city.country or '—',
            'lat': city.lat,
            'lon': city.lon,
            'days_count': len(city.days),
            'type': 'city'
        })
    for day in days:
        if not day.city_id and day.location:
            city_points.append({
                'id': day.id,
                'name': day.location,
                'country': '—',
                'lat': day.lat,
                'lon': day.lon,
                'days_count': 1,
                'type': 'day'
            })
    unique_points = {}
    for p in city_points:
        key = (round(p['lat'], 4), round(p['lon'], 4))
        if key not in unique_points or p['type'] == 'city':
            unique_points[key] = p
    city_list = list(unique_points.values())
    return render_template('worldmap.html', cities=city_list)

@app.route('/wishlist', methods=['GET', 'POST'])
def wishlist():
    if request.method == 'POST':
        name = request.form.get('name')
        lat = request.form.get('lat')
        lon = request.form.get('lon')
        desc = request.form.get('description')
        cat = request.form.get('category')
        if name and lat and lon:
            w = Wishlist(name=name, lat=float(lat), lon=float(lon), description=desc, category=cat)
            db.session.add(w)
            db.session.commit()
            check_achievements()
        return redirect(url_for('wishlist'))
    items = Wishlist.query.all()
    return render_template('wishlist.html', items=items)

@app.route('/delete_wishlist/<int:id>', methods=['POST'])
def delete_wishlist(id):
    item = Wishlist.query.get_or_404(id)
    db.session.delete(item)
    db.session.commit()
    check_achievements()
    return redirect(url_for('wishlist'))

@app.route('/wishlist/nearby')
def wishlist_nearby():
    lat = request.args.get('lat', type=float)
    lon = request.args.get('lon', type=float)
    if lat is None or lon is None:
        return jsonify([])
    radius_km = 20
    items = Wishlist.query.all()
    result = []
    for item in items:
        dist = haversine(lat, lon, item.lat, item.lon)
        if dist <= radius_km:
            result.append({
                'id': item.id,
                'name': item.name,
                'lat': item.lat,
                'lon': item.lon,
                'description': item.description,
                'distance': round(dist, 1)
            })
    return jsonify(sorted(result, key=lambda x: x['distance']))

@app.route('/stats')
def stats():
    trips = Trip.query.all()
    total_trips = len(trips)
    total_days = sum(len(t.days) for t in trips)
    total_photos = sum(len(t.photos) for t in trips)
    total_distance = sum(sum(d.distance or 0 for d in t.days) for t in trips)
    total_budget = sum(t.budget or 0 for t in trips)
    avg_rating = 0
    ratings = [d.rating for t in trips for d in t.days if d.rating]
    if ratings:
        avg_rating = sum(ratings) / len(ratings)
    groups = defaultdict(lambda: {'trips': 0, 'days': 0, 'distance': 0, 'budget': 0})
    for t in trips:
        cat = t.category or 'Без категории'
        groups[cat]['trips'] += 1
        groups[cat]['days'] += len(t.days)
        groups[cat]['distance'] += sum(d.distance or 0 for d in t.days)
        groups[cat]['budget'] += t.budget or 0
    trip_stats = []
    for t in trips:
        d_cnt = len(t.days)
        ph_cnt = len(t.photos)
        dist = sum(d.distance or 0 for d in t.days)
        budget = t.budget or 0
        avg_rat = 0
        rat_list = [d.rating for d in t.days if d.rating]
        if rat_list:
            avg_rat = sum(rat_list) / len(rat_list)
        trip_stats.append({
            'title': t.title,
            'category': t.category or 'Без категории',
            'days': d_cnt,
            'photos': ph_cnt,
            'distance': round(dist, 1),
            'budget': budget,
            'avg_rating': round(avg_rat, 1)
        })
    return render_template('stats.html',
        total_trips=total_trips,
        total_days=total_days,
        total_photos=total_photos,
        total_distance=round(total_distance, 1),
        total_budget=round(total_budget, 2),
        avg_rating=round(avg_rating, 1),
        groups=groups,
        trip_stats=trip_stats
    )

@app.route('/tags')
def tags_page():
    tag_data = get_all_tags()
    return render_template('tags.html', tag_data=tag_data)

@app.route('/map')
def show_map():
    start_coords = (55.7558, 37.6173)
    folium_map = folium.Map(location=start_coords, zoom_start=10)
    folium.Marker([55.7558, 37.6173], popup="Красная площадь", icon=folium.Icon(color="red")).add_to(folium_map)
    return folium_map._repr_html_()

@app.route('/random_trip')
def random_trip():
    import random
    trips = Trip.query.all()
    if not trips:
        return redirect(url_for('index'))
    trip = random.choice(trips)
    return redirect(url_for('trip', trip_id=trip.id))

@app.route('/choose_trip')
def choose_trip():
    trips = Trip.query.all()
    return render_template('choose_trip.html', trips=trips)

@app.route('/backup')
def backup():
    db_path = os.path.join(os.getcwd(), 'travel.db')
    if os.path.exists(db_path):
        return send_file(db_path, as_attachment=True, download_name='travel_backup.db')
    else:
        return redirect(url_for('index'))

# ---------- НОВЫЕ МАРШРУТЫ ВЕРСИИ 4.5 ----------
@app.route('/my_trail')
def my_trail():
    days = Day.query.filter(Day.lat.isnot(None), Day.lon.isnot(None)).order_by(Day.date).all()
    points = []
    for day in days:
        points.append({
            'lat': day.lat,
            'lon': day.lon,
            'date': day.date,
            'location': day.location,
            'day_id': day.id,
            'trip_title': day.trip.title
        })
    return render_template('my_trail.html', points=points)

@app.route('/routes')
def routes():
    trips = Trip.query.all()
    trip1 = None; trip2 = None; trip3 = None
    if request.args.get('trip1'):
        trip1 = Trip.query.get(int(request.args.get('trip1')))
    if request.args.get('trip2'):
        trip2 = Trip.query.get(int(request.args.get('trip2')))
    if request.args.get('trip3'):
        trip3 = Trip.query.get(int(request.args.get('trip3')))
    return render_template('routes.html', trips=trips, trip1=trip1, trip2=trip2, trip3=trip3)

@app.route('/gallery')
def gallery():
    days = Day.query.filter(Day.photo.isnot(None)).order_by(Day.date.desc()).all()
    return render_template('gallery.html', days=days)

@app.route('/trip/<int:trip_id>/packing', methods=['GET', 'POST'])
def packing(trip_id):
    trip = Trip.query.get_or_404(trip_id)
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'add':
            item_name = request.form.get('item_name')
            if item_name:
                new_item = TripPacking(trip_id=trip_id, item_name=item_name, checked=0)
                db.session.add(new_item)
                db.session.commit()
        elif action == 'toggle':
            item_id = request.form.get('item_id')
            item = TripPacking.query.get(item_id)
            if item:
                item.checked = 0 if item.checked else 1
                db.session.commit()
        elif action == 'delete':
            item_id = request.form.get('item_id')
            item = TripPacking.query.get(item_id)
            if item:
                db.session.delete(item)
                db.session.commit()
        elif action == 'apply_template':
            template_id = request.form.get('template_id')
            template = PackingTemplate.query.get(template_id)
            if template:
                for t_item in template.items:
                    existing = TripPacking.query.filter_by(trip_id=trip_id, item_name=t_item.name).first()
                    if not existing:
                        new_item = TripPacking(trip_id=trip_id, item_name=t_item.name, checked=0)
                        db.session.add(new_item)
                db.session.commit()
        return redirect(url_for('packing', trip_id=trip_id))
    items = TripPacking.query.filter_by(trip_id=trip_id).all()
    templates = PackingTemplate.query.all()
    return render_template('packing.html', trip=trip, items=items, templates=templates)

@app.route('/templates', methods=['GET', 'POST'])
def packing_templates():
    if request.method == 'POST':
        action = request.form.get('action')
        if action == 'create':
            name = request.form.get('name')
            if name:
                template = PackingTemplate(name=name)
                db.session.add(template)
                db.session.commit()
        elif action == 'delete':
            template_id = request.form.get('template_id')
            template = PackingTemplate.query.get(template_id)
            if template:
                db.session.delete(template)
                db.session.commit()
        elif action == 'add_item':
            template_id = request.form.get('template_id')
            item_name = request.form.get('item_name')
            template = PackingTemplate.query.get(template_id)
            if template and item_name:
                new_item = PackingTemplateItem(name=item_name, template_id=template_id)
                db.session.add(new_item)
                db.session.commit()
        elif action == 'delete_item':
            item_id = request.form.get('item_id')
            item = PackingTemplateItem.query.get(item_id)
            if item:
                db.session.delete(item)
                db.session.commit()
        return redirect(url_for('packing_templates'))
    templates = PackingTemplate.query.all()
    return render_template('packing_templates.html', templates=templates)

# ---------- ИНИЦИАЛИЗАЦИЯ ДОСТИЖЕНИЙ ----------
with app.app_context():
    db.create_all()
    try:
        db.session.execute('ALTER TABLE trip ADD COLUMN slug VARCHAR(36) UNIQUE')
        db.session.commit()
    except:
        pass
    try:
        db.session.execute('ALTER TABLE trip ADD COLUMN views INTEGER DEFAULT 0')
        db.session.commit()
    except:
        pass
    try:
        db.session.execute('ALTER TABLE day ADD COLUMN views INTEGER DEFAULT 0')
        db.session.commit()
    except:
        pass
    if Achievement.query.count() == 0:
        achievements_data = [
            ('Новичок', 'Создать первую поездку', '🚀', 'Поездки', 1, 'trips_count'),
            ('Путешественник', 'Создать 5 поездок', '🚀', 'Поездки', 5, 'trips_count'),
            ('Искатель приключений', 'Создать 10 поездок', '🚀', 'Поездки', 10, 'trips_count'),
            ('Мастер маршрутов', 'Создать 25 поездок', '🚀', 'Поездки', 25, 'trips_count'),
            ('Легенда', 'Создать 50 поездок', '🚀', 'Поездки', 50, 'trips_count'),
            ('Мировой странник', 'Создать 100 поездок', '🚀', 'Поездки', 100, 'trips_count'),
            ('Первый день', 'Добавить первый день', '📅', 'Дни', 1, 'days_count'),
            ('Неделя в пути', 'Суммарно 7 дней', '📅', 'Дни', 7, 'days_count'),
            ('Месяц странствий', 'Суммарно 30 дней', '📅', 'Дни', 30, 'days_count'),
            ('Полгода в дороге', 'Суммарно 180 дней', '📅', 'Дни', 180, 'days_count'),
            ('Год путешествий', 'Суммарно 365 дней', '📅', 'Дни', 365, 'days_count'),
            ('Пятилетка', 'Суммарно 1825 дней', '📅', 'Дни', 1825, 'days_count'),
            ('Первый город', 'Посетить свой первый город', '🏙️', 'Города', 1, 'cities_count'),
            ('Коллекционер городов', 'Посетить 10 городов', '🏙️', 'Города', 10, 'cities_count'),
            ('Городской гид', 'Посетить 50 городов', '🏙️', 'Города', 50, 'cities_count'),
            ('Мэр мира', 'Посетить 100 городов', '🏙️', 'Города', 100, 'cities_count'),
            ('Гражданин мира', 'Посетить 200 городов', '🏙️', 'Города', 200, 'cities_count'),
            ('Фотограф-любитель', 'Загрузить 10 фото', '📸', 'Фото', 10, 'photos_count'),
            ('Фотоохотник', 'Загрузить 50 фото', '📸', 'Фото', 50, 'photos_count'),
            ('Фото-гуру', 'Загрузить 100 фото', '📸', 'Фото', 100, 'photos_count'),
            ('Мастер объектива', 'Загрузить 500 фото', '📸', 'Фото', 500, 'photos_count'),
            ('Миллионер памяти', 'Загрузить 1000 фото', '📸', 'Фото', 1000, 'photos_count'),
            ('Первый кадр', 'Загрузить первое видео', '🎥', 'Видео', 1, 'videos_count'),
            ('Режиссёр', 'Загрузить 5 видео', '🎥', 'Видео', 5, 'videos_count'),
            ('Киноман', 'Загрузить 20 видео', '🎥', 'Видео', 20, 'videos_count'),
            ('Блогер', 'Написать 10 заметок', '📝', 'Заметки', 10, 'notes_count'),
            ('Журналист', 'Написать 50 заметок', '📝', 'Заметки', 50, 'notes_count'),
            ('Писатель', 'Написать 100 заметок', '📝', 'Заметки', 100, 'notes_count'),
            ('Летописец', 'Написать 500 заметок', '📝', 'Заметки', 500, 'notes_count'),
            ('Критик', 'Поставить рейтинг 10 дням', '⭐', 'Рейтинг', 10, 'ratings_count'),
            ('Эксперт', 'Поставить рейтинг 50 дням', '⭐', 'Рейтинг', 50, 'ratings_count'),
            ('Знаток', 'Поставить рейтинг 100 дням', '⭐', 'Рейтинг', 100, 'ratings_count'),
            ('Теггер', 'Добавить теги в 5 дней', '🏷️', 'Теги', 5, 'tagged_days_count'),
            ('Организатор', 'Использовать 10 разных тегов', '🏷️', 'Теги', 10, 'unique_tags_count'),
            ('Классификатор', 'Использовать 30 разных тегов', '🏷️', 'Теги', 30, 'unique_tags_count'),
            ('Энциклопедия', 'Использовать 100 разных тегов', '🏷️', 'Теги', 100, 'unique_tags_count'),
            ('Пешеход', 'Суммарно пройти 10 км', '🚶', 'Расстояние', 10, 'distance_km'),
            ('Маленький марафон', 'Суммарно пройти 100 км', '🚶', 'Расстояние', 100, 'distance_km'),
            ('Турист', 'Суммарно пройти 500 км', '🚶', 'Расстояние', 500, 'distance_km'),
            ('Исследователь', 'Суммарно пройти 1000 км', '🚶', 'Расстояние', 1000, 'distance_km'),
            ('Маяк', 'Суммарно пройти 5000 км', '🚶', 'Расстояние', 5000, 'distance_km'),
            ('Экватор', 'Суммарно пройти 10000 км', '🚶', 'Расстояние', 10000, 'distance_km'),
            ('Экономный', 'Общий бюджет < 10000 ₽', '💰', 'Бюджет', 10000, 'budget_less'),
            ('Средний класс', 'Общий бюджет 10000–50000 ₽', '💰', 'Бюджет', 50000, 'budget_between'),
            ('Богатый путешественник', 'Общий бюджет > 100000 ₽', '💰', 'Бюджет', 100000, 'budget_greater'),
            ('Картограф', 'Добавить 10 точек маршрута', '🗺️', 'Точки', 10, 'points_count'),
            ('Топограф', 'Добавить 50 точек', '🗺️', 'Точки', 50, 'points_count'),
            ('Навигатор', 'Добавить 100 точек', '🗺️', 'Точки', 100, 'points_count'),
            ('Создатель карт', 'Добавить 500 точек', '🗺️', 'Точки', 500, 'points_count'),
            ('Всё и сразу', 'Заполнить все поля дня', '🎯', 'Специальные', 0, 'all_fields_filled'),
            ('Идеальный маршрут', 'Поездка с 10+ днями с координатами и фото', '🎯', 'Специальные', 0, 'perfect_trip'),
            ('Долгая дорога', 'Поездка с расстоянием > 1000 км', '🎯', 'Специальные', 0, 'long_trip_distance'),
            ('Мегапоездка', 'Поездка с 20+ днями', '🎯', 'Специальные', 0, 'many_days_trip'),
            ('Мастер планирования', 'Установить дату старта для 5 поездок', '🎯', 'Специальные', 0, 'planning_master'),
            ('Синоптик', 'Выбрать погоду для 10 дней', '🎯', 'Специальные', 0, 'weather_forecaster'),
            ('Видео-блогер', 'Загрузить видео в 3 дня', '🎯', 'Специальные', 0, 'video_blogger'),
            ('Поэт', 'Написать заметку длиной > 500 символов', '🎯', 'Специальные', 0, 'long_note'),
            ('Рассказчик', 'Написать заметку > 1000 символов', '🎯', 'Специальные', 0, 'long_note_1000'),
            ('Романтик', 'Добавить заметку с "любовь" или "счастье"', '🎯', 'Специальные', 0, 'romantic'),
            ('Экстремал', 'Добавить точку с названием "экстрим" или "опасно"', '🎯', 'Специальные', 0, 'extreme_point'),
            ('Планировщик', 'Создать поездку с датой старта в будущем', '🎯', 'Специальные', 0, 'future_planner'),
            ('Пунктуальный', 'Все дни имеют заполненную дату (100%)', '🎯', 'Специальные', 0, 'all_days_have_date'),
            ('Вечный странник', 'Иметь поездки в 3 разных категориях', '🎯', 'Специальные', 0, 'multiple_categories_3'),
            ('Глобус', 'Иметь поездки в 5 разных категориях', '🎯', 'Специальные', 0, 'multiple_categories_5'),
            ('Мультизадачник', 'Иметь 3 активные поездки одновременно', '🎯', 'Специальные', 0, 'active_trips_3'),
            ('Историк', 'Просмотреть историю изменений дня', '🎯', 'Специальные', 0, 'history_viewer'),
            ('Коллаборант', 'Поделиться поездкой (сгенерировать публичную ссылку)', '🎯', 'Специальные', 0, 'sharer'),
            ('Экспортёр', 'Скачать PDF поездки', '🎯', 'Специальные', 0, 'pdf_exporter'),
            ('Кампанейский', 'Добавить попутчиков в 5 дней', '🤝', 'Попутчики', 5, 'companions_days_count'),
            ('Дружная компания', 'Добавить попутчиков в 20 дней', '🤝', 'Попутчики', 20, 'companions_days_count'),
            ('Планировщик', 'Создать поездку с датой старта в будущем', '📆', 'Календарь', 0, 'future_planner'),
            ('Пунктуальный', 'Все дни имеют заполненную дату (100%)', '📆', 'Календарь', 0, 'all_days_have_date'),
            ('Мечтатель', 'Добавить первое место в вишлист', '⭐', 'Вишлист', 1, 'wishlist_count'),
            ('Коллекционер желаний', 'Добавить 10 мест в вишлист', '⭐', 'Вишлист', 10, 'wishlist_count'),
            ('Искатель', 'Добавить 50 мест в вишлист', '⭐', 'Вишлист', 50, 'wishlist_count'),
            ('Экспортёр', 'Скачать PDF поездки', '📎', 'Прочие', 0, 'pdf_exporter'),
            ('Вечный странник', 'Иметь поездки в 3 разных категориях', '📎', 'Прочие', 0, 'multiple_categories_3'),
            ('Глобус', 'Иметь поездки в 5 разных категориях', '📎', 'Прочие', 0, 'multiple_categories_5'),
            ('Мультизадачник', 'Иметь 3 активные поездки одновременно', '📎', 'Прочие', 0, 'active_trips_3'),
            ('Историк', 'Просмотреть историю изменений дня', '📎', 'Прочие', 0, 'history_viewer'),
            ('Коллаборант', 'Поделиться поездкой', '📎', 'Прочие', 0, 'sharer'),
            ('Эко-турист', 'Посетить 5 парков/заповедников (по тегам)', '🏞️', 'Тематические', 0, 'eco_tourist'),
            ('Гурман', 'Посетить 10 ресторанов/кафе (по тегам)', '🏞️', 'Тематические', 0, 'gourmet'),
            ('Культурный', 'Посетить 5 музеев (по тегам)', '🏞️', 'Тематические', 0, 'cultural'),
            ('Религиозный', 'Посетить 3 храма (по тегам)', '🏞️', 'Тематические', 0, 'religious'),
            ('Природный', 'Посетить 5 природных мест (по тегам)', '🏞️', 'Тематические', 0, 'natural'),
            ('Городской', 'Посетить 10 городов (по location)', '🏞️', 'Тематические', 0, 'urban'),
            ('Морской', 'Посетить 5 мест у моря (по тегам)', '🏞️', 'Тематические', 0, 'sea'),
            ('Горный', 'Посетить 5 мест в горах (по тегам)', '🏞️', 'Тематические', 0, 'mountain'),
            ('Ночной', 'Добавить 5 точек с временем после 22:00', '🏞️', 'Тематические', 0, 'night_owl'),
            ('Конченый', 'Выполнить все достижения', '👑', 'Особые', 0, 'all_achievements')
        ]
        for name, desc, icon, category, target, cond in achievements_data:
            ach = Achievement(name=name, description=desc, icon=icon, category=category, target_value=target, condition_type=cond)
            db.session.add(ach)
        db.session.commit()
        print("100 достижений созданы (v4.5).")

if __name__ == '__main__':
    app.run(debug=True)