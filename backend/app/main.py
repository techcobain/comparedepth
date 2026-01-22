import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from .config import settings
from .api.routes import router
from .services.order_book import order_book_manager


# Background tasks storage
background_tasks = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifespan - startup and shutdown."""
    # Import here to avoid circular imports
    from .services.lighter import LighterClient
    from .services.hyperliquid import HyperliquidClient, set_hyperliquid_client
    from .services.extended import ExtendedClient, set_extended_client
    from .services.pacifica import PacificaClient, set_pacifica_client
    from .services.edgex import EdgeXClient, set_edgex_client
    from .services.paradex import ParadexClient, set_paradex_client
    from .services.binance import BinanceClient, set_binance_client
    from .services.bybit import BybitClient, set_bybit_client
    from .services.market_discovery import MarketDiscovery
    
    # Discover markets available on all exchanges
    print("=" * 50)
    print("Starting Order Book Depth Dashboard API")
    print("=" * 50)
    
    discovery = MarketDiscovery(order_book_manager)
    num_markets = await discovery.register_discovered_markets()
    
    if num_markets == 0:
        print("WARNING: No markets discovered! WebSocket clients will have nothing to subscribe to.")
    else:
        print(f"Successfully registered {num_markets} markets")
    
    # Create WebSocket clients
    lighter_client = LighterClient(order_book_manager)
    hyperliquid_client = HyperliquidClient(order_book_manager)
    extended_client = ExtendedClient(order_book_manager)
    pacifica_client = PacificaClient(order_book_manager)
    edgex_client = EdgeXClient(order_book_manager)
    paradex_client = ParadexClient(order_book_manager)
    binance_client = BinanceClient(order_book_manager)
    bybit_client = BybitClient(order_book_manager)
    
    # Register clients globally so routes can access them
    set_hyperliquid_client(hyperliquid_client)
    set_extended_client(extended_client)
    set_pacifica_client(pacifica_client)
    set_edgex_client(edgex_client)
    set_paradex_client(paradex_client)
    set_binance_client(binance_client)
    set_bybit_client(bybit_client)
    
    # Start WebSocket connections in background
    lighter_task = asyncio.create_task(lighter_client.connect_with_retry())
    hl_task = asyncio.create_task(hyperliquid_client.run())
    extended_task = asyncio.create_task(extended_client.run())
    pacifica_task = asyncio.create_task(pacifica_client.run())
    edgex_task = asyncio.create_task(edgex_client.run())
    paradex_task = asyncio.create_task(paradex_client.run())
    binance_task = asyncio.create_task(binance_client.run())
    bybit_task = asyncio.create_task(bybit_client.run())
    
    background_tasks.extend([lighter_task, hl_task, extended_task, pacifica_task, edgex_task, paradex_task, binance_task, bybit_task])
    
    print("WebSocket connections starting...")
    print("=" * 50)
    
    yield
    
    # Shutdown: cancel background tasks
    print("Shutting down WebSocket connections...")
    for task in background_tasks:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="Order Book Depth Dashboard API",
    description="Compare order book depth between Lighter and Hyperliquid exchanges",
    version="1.0.0",
    lifespan=lifespan
)

# Configure CORS (for development)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router, prefix="/api/v1")

# Serve frontend static files in production
# The frontend build output will be at ../frontend/dist relative to backend
FRONTEND_DIR = Path(__file__).parent.parent.parent / "frontend" / "dist"

if FRONTEND_DIR.exists():
    print(f"Serving frontend from: {FRONTEND_DIR}")
    # Mount static assets
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")
    
    # Serve index.html for all non-API routes (SPA support)
    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        """Serve the SPA for all non-API routes."""
        # Don't intercept API routes
        if full_path.startswith("api/"):
            return {"error": "Not found"}
        
        index_file = FRONTEND_DIR / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return {"error": "Frontend not built"}
else:
    @app.get("/")
    async def root():
        """Root endpoint when frontend is not built."""
        return {
            "message": "Order Book Depth Dashboard API",
            "docs": "/docs",
            "health": "/api/v1/health",
            "note": "Frontend not built. Run 'npm run build' in frontend directory."
        }
