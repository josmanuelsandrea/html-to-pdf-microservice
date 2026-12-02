#!/bin/bash
set -e

SERVICE=html-to-pdf
DIR=/services/html-to-pdf-microservice

echo "Pulling latest changes..."
git -C "$DIR" pull

echo "Installing dependencies..."
pip install -r "$DIR/requirements.txt" --quiet

echo "Restarting service..."
systemctl restart "$SERVICE"
systemctl status "$SERVICE" --no-pager
