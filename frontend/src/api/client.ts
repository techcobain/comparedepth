import type { ExchangeDepthResponse, MarketsResponse, HealthResponse } from '../types';

const API_BASE = import.meta.env.VITE_API_URL || '/api/v1';

class ApiClient {
  private baseUrl: string;

  constructor(baseUrl: string) {
    this.baseUrl = baseUrl;
  }

  private async fetch<T>(endpoint: string): Promise<T> {
    const response = await fetch(`${this.baseUrl}${endpoint}`);
    
    if (!response.ok) {
      throw new Error(`API error: ${response.status} ${response.statusText}`);
    }
    
    return response.json();
  }

  async getHealth(): Promise<HealthResponse> {
    return this.fetch<HealthResponse>('/health');
  }

  async getMarkets(): Promise<MarketsResponse> {
    return this.fetch<MarketsResponse>('/markets');
  }

  async getDepth(symbol: string): Promise<ExchangeDepthResponse> {
    return this.fetch<ExchangeDepthResponse>(`/depth/${encodeURIComponent(symbol)}`);
  }
}

export const apiClient = new ApiClient(API_BASE);
