import { useState, useEffect, useCallback, useRef } from 'react';
import { apiClient } from '../api/client';
import type { ExchangeDepthResponse, MarketInfo } from '../types';

const POLL_INTERVAL = 500; // 500ms

export function useMarkets() {
  const [markets, setMarkets] = useState<MarketInfo[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    const fetchMarkets = async () => {
      try {
        const response = await apiClient.getMarkets();
        if (mounted) {
          setMarkets(response.markets);
          setError(null);
        }
      } catch (err) {
        if (mounted) {
          setError(err instanceof Error ? err.message : 'Failed to fetch markets');
        }
      } finally {
        if (mounted) {
          setLoading(false);
        }
      }
    };

    fetchMarkets();

    // Refresh markets every 30 seconds
    const interval = setInterval(fetchMarkets, 30000);

    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, []);

  return { markets, loading, error };
}

export function useOrderBook(symbol: string | null) {
  const [data, setData] = useState<ExchangeDepthResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<number | null>(null);

  const fetchDepth = useCallback(async () => {
    if (!symbol) return;

    try {
      const response = await apiClient.getDepth(symbol);
      setData(response);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch depth');
    }
  }, [symbol]);

  useEffect(() => {
    if (!symbol) {
      setData(null);
      setLoading(false);
      return;
    }

    setLoading(true);
    
    // Initial fetch
    fetchDepth().finally(() => setLoading(false));

    // Start polling
    intervalRef.current = window.setInterval(fetchDepth, POLL_INTERVAL);

    return () => {
      if (intervalRef.current) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [symbol, fetchDepth]);

  return { data, loading, error, refetch: fetchDepth };
}

export function useHealth() {
  const [connected, setConnected] = useState({
    lighter: false,
    hyperliquid: false,
    extended: false,
    pacifica: false,
    edgex: false,
    paradex: false,
    binance: false,
    bybit: false,
  });

  useEffect(() => {
    const checkHealth = async () => {
      try {
        const health = await apiClient.getHealth();
        setConnected({
          lighter: health.lighter_connected,
          hyperliquid: health.hyperliquid_connected,
          extended: health.extended_connected,
          pacifica: health.pacifica_connected,
          edgex: health.edgex_connected,
          paradex: health.paradex_connected,
          binance: health.binance_connected,
          bybit: health.bybit_connected,
        });
      } catch {
        setConnected({ lighter: false, hyperliquid: false, extended: false, pacifica: false, edgex: false, paradex: false, binance: false, bybit: false });
      }
    };

    checkHealth();
    const interval = setInterval(checkHealth, 5000);

    return () => clearInterval(interval);
  }, []);

  return connected;
}
