# app.py (основное приложение)
from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime
import os

app = Flask(__name__)
app.config['SECRET_KEY'] = 'your-secret-key-here'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///blog.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db = SQLAlchemy(app)

# Модели базы данных
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(128))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    posts = db.relationship('Post', backref='author', lazy=True)
    comments = db.relationship('Comment', backref='author', lazy=True)
    subscriptions = db.relationship('Subscription', foreign_keys='Subscription.subscriber_id', backref='subscriber', lazy=True)
    subscribers = db.relationship('Subscription', foreign_keys='Subscription.subscribed_to_id', backref='subscribed_to', lazy=True)

class Post(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    is_private = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    comments = db.relationship('Comment', backref='post', lazy=True, cascade='all, delete-orphan')
    tags = db.relationship('Tag', secondary='post_tags', backref='posts', lazy=True)

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    post_id = db.Column(db.Integer, db.ForeignKey('post.id'), nullable=False)

class Tag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)

post_tags = db.Table('post_tags',
    db.Column('post_id', db.Integer, db.ForeignKey('post.id'), primary_key=True),
    db.Column('tag_id', db.Integer, db.ForeignKey('tag.id'), primary_key=True)
)

class Subscription(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    subscriber_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    subscribed_to_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

# Маршруты приложения
@app.route('/')
def index():
    if 'user_id' in session:
        # Получаем посты от пользователей, на которых подписан текущий пользователь
        user_subscriptions = Subscription.query.filter_by(subscriber_id=session['user_id']).all()
        subscribed_user_ids = [sub.subscribed_to_id for sub in user_subscriptions]
        
        posts = Post.query.filter(
            (Post.user_id.in_(subscribed_user_ids)) | (Post.is_private == False)
        ).order_by(Post.created_at.desc()).all()
        
        return render_template('index.html', posts=posts)
    else:
        # Показываем только публичные посты для неавторизованных пользователей
        posts = Post.query.filter_by(is_private=False).order_by(Post.created_at.desc()).all()
        return render_template('index.html', posts=posts)

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        username = request.form['username']
        email = request.form['email']
        password = request.form['password']
        
        if User.query.filter_by(username=username).first():
            flash('Username already exists')
            return redirect(url_for('register'))
        
        if User.query.filter_by(email=email).first():
            flash('Email already registered')
            return redirect(url_for('register'))
        
        hashed_password = generate_password_hash(password)
        new_user = User(username=username, email=email, password_hash=hashed_password)
        db.session.add(new_user)
        db.session.commit()
        
        flash('Registration successful. Please log in.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']
        
        user = User.query.filter_by(username=username).first()
        
        if user and check_password_hash(user.password_hash, password):
            session['user_id'] = user.id
            session['username'] = user.username
            flash('Login successful!')
            return redirect(url_for('index'))
        else:
            flash('Invalid username or password')
    
    return render_template('login.html')

@app.route('/logout')
def logout():
    session.clear()
    flash('You have been logged out')
    return redirect(url_for('index'))

@app.route('/create_post', methods=['GET', 'POST'])
def create_post():
    if 'user_id' not in session:
        flash('Please log in to create a post')
        return redirect(url_for('login'))
    
    if request.method == 'POST':
        title = request.form['title']
        content = request.form['content']
        is_private = 'is_private' in request.form
        tag_names = request.form.get('tags', '').split(',')
        
        new_post = Post(
            title=title, 
            content=content, 
            is_private=is_private,
            user_id=session['user_id']
        )
        
        # Обработка тегов
        for tag_name in tag_names:
            tag_name = tag_name.strip()
            if tag_name:
                tag = Tag.query.filter_by(name=tag_name).first()
                if not tag:
                    tag = Tag(name=tag_name)
                    db.session.add(tag)
                new_post.tags.append(tag)
        
        db.session.add(new_post)
        db.session.commit()
        
        flash('Post created successfully!')
        return redirect(url_for('index'))
    
    return render_template('create_post.html')

@app.route('/edit_post/<int:post_id>', methods=['GET', 'POST'])
def edit_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    if 'user_id' not in session or post.user_id != session['user_id']:
        flash('You do not have permission to edit this post')
        return redirect(url_for('index'))
    
    if request.method == 'POST':
        post.title = request.form['title']
        post.content = request.form['content']
        post.is_private = 'is_private' in request.form
        post.updated_at = datetime.utcnow()
        
        # Обновление тегов
        tag_names = request.form.get('tags', '').split(',')
        post.tags = []
        for tag_name in tag_names:
            tag_name = tag_name.strip()
            if tag_name:
                tag = Tag.query.filter_by(name=tag_name).first()
                if not tag:
                    tag = Tag(name=tag_name)
                    db.session.add(tag)
                post.tags.append(tag)
        
        db.session.commit()
        flash('Post updated successfully!')
        return redirect(url_for('view_post', post_id=post.id))
    
    tags = ', '.join([tag.name for tag in post.tags])
    return render_template('edit_post.html', post=post, tags=tags)

@app.route('/delete_post/<int:post_id>')
def delete_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    if 'user_id' not in session or post.user_id != session['user_id']:
        flash('You do not have permission to delete this post')
        return redirect(url_for('index'))
    
    db.session.delete(post)
    db.session.commit()
    flash('Post deleted successfully!')
    return redirect(url_for('index'))

@app.route('/post/<int:post_id>')
def view_post(post_id):
    post = Post.query.get_or_404(post_id)
    
    # Проверка доступа к приватному посту
    if post.is_private and ('user_id' not in session or post.user_id != session['user_id']):
        flash('This is a private post')
        return redirect(url_for('index'))
    
    return render_template('view_post.html', post=post)

@app.route('/add_comment/<int:post_id>', methods=['POST'])
def add_comment(post_id):
    if 'user_id' not in session:
        flash('Please log in to comment')
        return redirect(url_for('login'))
    
    post = Post.query.get_or_404(post_id)
    content = request.form['content']
    
    new_comment = Comment(
        content=content,
        user_id=session['user_id'],
        post_id=post_id
    )
    
    db.session.add(new_comment)
    db.session.commit()
    
    flash('Comment added successfully!')
    return redirect(url_for('view_post', post_id=post_id))

@app.route('/subscribe/<int:user_id>')
def subscribe(user_id):
    if 'user_id' not in session:
        flash('Please log in to subscribe')
        return redirect(url_for('login'))
    
    if session['user_id'] == user_id:
        flash('You cannot subscribe to yourself')
        return redirect(url_for('index'))
    
    # Проверяем, не подписан ли уже пользователь
    existing_subscription = Subscription.query.filter_by(
        subscriber_id=session['user_id'],
        subscribed_to_id=user_id
    ).first()
    
    if existing_subscription:
        flash('You are already subscribed to this user')
        return redirect(url_for('index'))
    
    new_subscription = Subscription(
        subscriber_id=session['user_id'],
        subscribed_to_id=user_id
    )
    
    db.session.add(new_subscription)
    db.session.commit()
    
    flash('Subscription successful!')
    return redirect(url_for('index'))

@app.route('/unsubscribe/<int:user_id>')
def unsubscribe(user_id):
    if 'user_id' not in session:
        flash('Please log in to unsubscribe')
        return redirect(url_for('login'))
    
    subscription = Subscription.query.filter_by(
        subscriber_id=session['user_id'],
        subscribed_to_id=user_id
    ).first()
    
    if subscription:
        db.session.delete(subscription)
        db.session.commit()
        flash('Unsubscribed successfully!')
    else:
        flash('You are not subscribed to this user')
    
    return redirect(url_for('index'))

@app.route('/tags')
def tags():
    tag_name = request.args.get('tag')
    if tag_name:
        tag = Tag.query.filter_by(name=tag_name).first()
        if tag:
            posts = tag.posts
            if 'user_id' not in session:
                posts = [post for post in posts if not post.is_private]
            return render_template('tags.html', tag=tag, posts=posts)
        else:
            flash('Tag not found')
            return redirect(url_for('index'))
    else:
        tags = Tag.query.all()
        return render_template('tags.html', tags=tags)
@app.errorhandler(404)
def not_found_error(error):
    return render_template('404.html'), 404

@app.errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('500.html'), 500

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True)