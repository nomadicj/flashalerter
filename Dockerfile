FROM python:3.15-alpine

ADD ./requirements.txt .

RUN pip install -r requirements.txt

ADD ./src/ .

# fallback attachment when an item image can't be downloaded (see flash_food.get_image)
COPY ./no-image-available.png .

CMD ["python3", "main.py"] 