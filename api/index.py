"""Entrypoint WSGI untuk deployment Vercel Serverless."""

from app import create_app

# Vercel secara otomatis mencari objek WSGI bernama `app`
app = create_app()
