#!/usr/bin/env python3
"""
CryptoBot AI - Main Application Entry Point
Основное приложение FastAPI для криптовалютного Telegram бота
"""

import os
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from loguru import logger
from starlette.middleware.errors import ServerErrorMiddleware

# Добавляем backend в PATH
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import settings
from database.connection import init_db, close_db
from api.routes import router as api_router
from api.telegram import telegram_bot
from services.trading_service import TradingService
from services.market_analysis import MarketAnalysisService
from services.mining_service import MiningService
from ai.prediction_engine import PredictionEngine
from utils.security import SecurityManager


# Настройка логирования
logger.remove()
logger.add(
    settings.LOG_FILE,
    rotation=settings.LOG_MAX_SIZE,
    retention=settings.LOG_BACKUP_COUNT,
    level=settings.LOG_LEVEL,
    format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | {message}"
)
logger.add(
    sys.stdout,
    level=settings.LOG_LEVEL,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | <level>{message}</level>"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Управление жизненным циклом приложения"""
    logger.info("🚀 Запуск CryptoBot AI...")
    
    # Инициализация базы данных
    await init_db()
    logger.info("✅ База данных инициализирована")
    
    # Инициализация сервисов
    app.state.trading_service = TradingService()
    app.state.market_analysis = MarketAnalysisService()
    app.state.mining_service = MiningService()
    app.state.prediction_engine = PredictionEngine()
    app.state.security = SecurityManager()
    
    logger.info("✅ Все сервисы инициализированы")
    
    # Запуск Telegram бота
    if settings.TELEGRAM_BOT_TOKEN:
        await telegram_bot.start_bot()
        logger.info("✅ Telegram бот запущен")
    
    # Запуск фоновых задач
    await app.state.market_analysis.start_price_monitoring()
    await app.state.trading_service.start_trading_engine()
    
    logger.info("🎉 CryptoBot AI успешно запущен!")
    
    yield
    
    # Очистка при остановке
    logger.info("🛑 Остановка CryptoBot AI...")
    await app.state.market_analysis.stop_price_monitoring()
    await app.state.trading_service.stop_trading_engine()
    await telegram_bot.stop_bot()
    await close_db()
    logger.info("✅ CryptoBot AI успешно остановлен")


# Создание приложения FastAPI
app = FastAPI(
    title="CryptoBot AI",
    description="Криптовалютный Telegram бот с искусственным интеллектом",
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
    lifespan=lifespan
)

# Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=settings.CORS_CREDENTIALS,
    allow_methods=settings.CORS_ALLOW_METHODS,
    allow_headers=settings.CORS_ALLOW_HEADERS,
)

app.add_middleware(ServerErrorMiddleware)


# Обработчик исключений
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Глобальная ошибка: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера", "error_type": type(exc).__name__}
    )


# Подключение маршрутов
app.include_router(api_router, prefix="/api")

# Подключение статических файлов и шаблонов
static_path = Path(__file__).parent.parent / "frontend"
if static_path.exists():
    app.mount("/static", StaticFiles(directory=str(static_path)), name="static")
    
    templates = Jinja2Templates(directory=str(static_path))
    
    @app.get("/app")
    async def serve_webapp(request: Request):
        """Основное Web App приложение"""
        return templates.TemplateResponse("app.html", {"request": request})
    
    @app.get("/")
    async def root():
        """Корневой маршрут"""
        return {
            "message": "🚀 CryptoBot AI API",
            "docs": "/api/docs",
            "app": "/app",
            "version": "1.0.0"
        }


# Health check
@app.get("/api/health", tags=["Health"])
async def health_check():
    """Проверка состояния приложения"""
    return {
        "status": "healthy",
        "version": "1.0.0",
        "services": {
            "database": "connected",
            "trading": app.state.trading_service.is_running if hasattr(app.state, 'trading_service') else False,
            "market_analysis": app.state.market_analysis.is_running if hasattr(app.state, 'market_analysis') else False,
            "mining": app.state.mining_service.is_running if hasattr(app.state, 'mining_service') else False,
            "ai_prediction": app.state.prediction_engine.is_ready if hasattr(app.state, 'prediction_engine') else False
        }
    }


# API статус
@app.get("/api/status", tags=["Status"])
async def get_status():
    """Получение статуса системы"""
    return {
        "trading_enabled": settings.TRADING_ENABLED,
        "mining_enabled": settings.MINING_ENABLED,
        "active_signals": await app.state.market_analysis.get_active_signals_count() if hasattr(app.state, 'market_analysis') else 0,
        "total_users": await app.state.trading_service.get_total_users() if hasattr(app.state, 'trading_service') else 0,
        "system_load": {
            "cpu": "N/A",
            "memory": "N/A",
            "disk": "N/A"
        }
    }


if __name__ == "__main__":
    import uvicorn
    
    logger.info("🔧 Запуск сервера разработки...")
    
    uvicorn.run(
        "main:app",
        host=settings.HOST,
        port=settings.PORT,
        reload=settings.DEBUG,
        workers=settings.WORKERS if not settings.DEBUG else 1,
        log_level=settings.LOG_LEVEL.lower()
    )