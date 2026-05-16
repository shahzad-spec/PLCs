'use client';

import React, { useState, useEffect } from 'react';
import { Activity, Zap, Server, RefreshCw, AlertCircle, CheckCircle, XCircle, ExternalLink } from 'lucide-react';

interface PLCInput {
  address: number;
  is_on: boolean;
  description: string;
  label: string;
}

interface PLCData {
  plc_name: string;
  timestamp: number;
  inputs: PLCInput[];
  holding_registers: Record<number, number>;
  connection_status: string;
  error_message: string | null;
  total_inputs_on: number;
  total_inputs: number;
}

interface PLCResponse {
  plcs: Record<string, PLCData>;
  timestamp?: number;
}

const PLC1_HOST = '10.130.40.10';
const PLC2_HOST = '10.130.40.20';

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8100';

export default function PLCMonitorPage() {
  const [plc1Data, setPlc1Data] = useState<PLCData | null>(null);
  const [plc2Data, setPlc2Data] = useState<PLCData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [refreshInterval] = useState(5000); // 5 seconds

  const fetchPLCData = async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/plc/status`);
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      const data: PLCResponse = await response.json();

      setPlc1Data(data.plcs['PLC 1 - Thermal Boiler'] || null);
      setPlc2Data(data.plcs['PLC 2 - Chiller System'] || null);
      setLastUpdated(new Date());
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to fetch PLC data');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchPLCData();

    if (autoRefresh) {
      const interval = setInterval(fetchPLCData, refreshInterval);
      return () => clearInterval(interval);
    }
  }, [autoRefresh]);

  const formatTime = (date: Date | null) => {
    if (!date) return 'Never';
    return date.toLocaleTimeString('en-US', {
      hour12: true,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit'
    });
  };

  const getStatusIcon = (status: string) => {
    switch (status) {
      case 'connected':
        return <CheckCircle className="w-5 h-5 text-green-500" />;
      case 'disconnected':
        return <XCircle className="w-5 h-5 text-red-500" />;
      case 'error':
        return <AlertCircle className="w-5 h-5 text-orange-500" />;
      default:
        return <RefreshCw className="w-5 h-5 text-gray-400" />;
    }
  };

  const getStatusColor = (status: string) => {
    switch (status) {
      case 'connected':
        return 'bg-green-500';
      case 'disconnected':
        return 'bg-red-500';
      case 'error':
        return 'bg-orange-500';
      default:
        return 'bg-gray-400';
    }
  };

  const PLCPanel = ({ data, host }: { data: PLCData | null; host: string }) => {
    if (!data) {
      return (
        <div className="card flex items-center justify-center h-64">
          <div className="text-center">
            <RefreshCw className="w-8 h-8 animate-spin mx-auto mb-2 text-gray-400" />
            <p className="text-gray-500">Loading...</p>
          </div>
        </div>
      );
    }

    return (
      <div className="card">
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-3">
            <div className={`w-3 h-3 rounded-full ${getStatusColor(data.connection_status)} animate-pulse`} />
            <h3 className="text-lg font-bold">{data.plc_name}</h3>
          </div>
          <div className="flex items-center space-x-2 text-sm text-gray-500">
            <Server className="w-4 h-4" />
            <span>{host}:502</span>
            {getStatusIcon(data.connection_status)}
          </div>
        </div>

        {/* Error Message */}
        {data.error_message && (
          <div className="mb-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
            <div className="flex items-center space-x-2 text-red-700 dark:text-red-300">
              <AlertCircle className="w-4 h-4" />
              <span className="text-sm">{data.error_message}</span>
            </div>
          </div>
        )}

        {/* Stats */}
        <div className="grid grid-cols-3 gap-4 mb-4">
          <div className="p-3 bg-blue-50 dark:bg-blue-900/20 rounded-lg">
            <div className="text-2xl font-bold text-blue-600">{data.total_inputs_on}</div>
            <div className="text-xs text-gray-600 dark:text-gray-400">Inputs ON</div>
          </div>
          <div className="p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
            <div className="text-2xl font-bold">{data.total_inputs}</div>
            <div className="text-xs text-gray-600 dark:text-gray-400">Total Inputs</div>
          </div>
          <div className="p-3 bg-purple-50 dark:bg-purple-900/20 rounded-lg">
            <div className="text-2xl font-bold text-purple-600">
              {Math.round((data.total_inputs_on / data.total_inputs) * 100)}%
            </div>
            <div className="text-xs text-gray-600 dark:text-gray-400">Active</div>
          </div>
        </div>

        {/* Register Values */}
        <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">HOLDING REGISTERS</div>
          <div className="flex space-x-4">
            <div className="flex-1">
              <div className="text-xs text-gray-500">%MW0 (Inputs 0-15)</div>
              <div className="font-mono text-sm">
                0x{data.holding_registers[0]?.toString(16).toUpperCase().padStart(4, '0') || '0000'}
              </div>
            </div>
            <div className="flex-1">
              <div className="text-xs text-gray-500">%MW1 (Inputs 16-23)</div>
              <div className="font-mono text-sm">
                0x{data.holding_registers[1]?.toString(16).toUpperCase().padStart(4, '0') || '0000'}
              </div>
            </div>
          </div>
        </div>

        {/* Input Status Grid */}
        <div>
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">INPUT STATUS</div>
          <div className="grid grid-cols-4 gap-2">
            {data.inputs.map((input) => (
              <div
                key={input.address}
                className={`
                  p-2 rounded-lg text-xs transition-all duration-200
                  ${input.is_on
                    ? 'bg-green-100 dark:bg-green-900/30 border-2 border-green-500'
                    : 'bg-gray-100 dark:bg-gray-700 border-2 border-gray-300 dark:border-gray-600'}
                `}
              >
                <div className="flex items-center justify-between mb-1">
                  <span className="font-semibold">{input.label}</span>
                  <div className={`w-2 h-2 rounded-full ${input.is_on ? 'bg-green-500 animate-pulse' : 'bg-gray-400'}`} />
                </div>
                {input.description && (
                  <div className={`text-xs ${input.is_on ? 'text-green-700 dark:text-green-300' : 'text-gray-500'}`}>
                    {input.description}
                  </div>
                )}
              </div>
            ))}
          </div>
        </div>

        {/* Binary View */}
        <div className="mt-4 p-3 bg-gray-900 dark:bg-black rounded-lg">
          <div className="text-xs font-semibold text-gray-400 mb-2">BINARY VIEW</div>
          <div className="space-y-1 font-mono text-xs">
            <div className="flex items-center space-x-2">
              <span className="text-gray-500">%MW0:</span>
              <span className="text-green-400">
                {Array(16).fill(0).map((_, i) => {
                  const bit = 15 - i;
                  const isSet = ((data.holding_registers[0] || 0) >> bit) & 1;
                  return isSet ? '1' : '0';
                }).join('')}
              </span>
              <span className="text-gray-500 text-xs">(Inputs 15-0)</span>
            </div>
            <div className="flex items-center space-x-2">
              <span className="text-gray-500">%MW1:</span>
              <span className="text-green-400">
                {Array(16).fill(0).map((_, i) => {
                  const bit = 15 - i;
                  const isSet = ((data.holding_registers[1] || 0) >> bit) & 1;
                  return isSet ? '1' : '0';
                }).join('')}
              </span>
              <span className="text-gray-500 text-xs">(Inputs 23-16)</span>
            </div>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="min-h-screen p-6">
      {/* Header */}
      <header className="mb-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center space-x-3">
            <div className="p-2 bg-blue-100 dark:bg-blue-900 rounded-lg">
              <Zap className="w-8 h-8 text-blue-600" />
            </div>
            <div>
              <h1 className="text-3xl font-bold">PLC Monitoring Dashboard</h1>
              <p className="text-gray-600 dark:text-gray-400">
                Real-time Modbus TCP monitoring &bull; Thermal Boiler &amp; Chiller Systems
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-4">
            {/* Auto Refresh Toggle */}
            <button
              onClick={() => setAutoRefresh(!autoRefresh)}
              className={`
                px-4 py-2 rounded-lg flex items-center space-x-2 transition-all
                ${autoRefresh
                  ? 'bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300'
                  : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-400'}
              `}
            >
              <RefreshCw className={`w-4 h-4 ${autoRefresh ? 'animate-spin' : ''}`} />
              <span className="text-sm font-medium">
                {autoRefresh ? 'Auto-Refresh: ON' : 'Auto-Refresh: OFF'}
              </span>
            </button>

            {/* Manual Refresh */}
            <button
              onClick={fetchPLCData}
              disabled={loading}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center space-x-2"
            >
              <RefreshCw className={`w-4 h-4 ${loading ? 'animate-spin' : ''}`} />
              <span className="text-sm font-medium">Refresh</span>
            </button>

            {/* Last Updated */}
            <div className="text-sm text-gray-500">
              <div className="text-xs">Last Updated</div>
              <div className="font-medium">{formatTime(lastUpdated)}</div>
            </div>
          </div>
        </div>

        {/* Error Banner */}
        {error && (
          <div className="mt-4 p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
            <div className="flex items-center space-x-2 text-red-700 dark:text-red-300">
              <AlertCircle className="w-5 h-5" />
              <span>{error}</span>
            </div>
          </div>
        )}
      </header>

      {/* Main Content */}
      <main className="space-y-6">
        {/* PLC Panels */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <PLCPanel data={plc1Data} host={PLC1_HOST} />
          <PLCPanel data={plc2Data} host={PLC2_HOST} />
        </div>

        {/* System Overview */}
        <div className="card">
          <h3 className="text-lg font-bold mb-4 flex items-center">
            <Activity className="w-5 h-5 mr-2" />
            System Overview
          </h3>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
            <div className="p-4 bg-gradient-to-br from-blue-500 to-blue-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {(plc1Data?.total_inputs_on || 0) + (plc2Data?.total_inputs_on || 0)}
              </div>
              <div className="text-sm opacity-80">Total Active Inputs</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-green-500 to-green-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc1Data?.connection_status === 'connected' && plc2Data?.connection_status === 'connected' ? '2/2' :
                  plc1Data?.connection_status === 'connected' || plc2Data?.connection_status === 'connected' ? '1/2' : '0/2'}
              </div>
              <div className="text-sm opacity-80">PLCs Connected</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-purple-500 to-purple-600 rounded-lg text-white">
              <div className="text-3xl font-bold">{plc1Data?.total_inputs_on || 0}</div>
              <div className="text-sm opacity-80">Thermal Boiler Active</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-orange-500 to-orange-600 rounded-lg text-white">
              <div className="text-3xl font-bold">{plc2Data?.total_inputs_on || 0}</div>
              <div className="text-sm opacity-80">Chiller System Active</div>
            </div>
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="mt-8 text-center text-sm text-gray-500 dark:text-gray-400">
        <p>PLC Monitoring Dashboard &bull; Modbus TCP Protocol</p>
        <p className="mt-1">
          PLC 1: {PLC1_HOST} &bull; PLC 2: {PLC2_HOST} &bull; Port: 502
        </p>
        {/* Loom 3 Operating Panel Link */}
        <div className="mt-4 p-4 bg-gradient-to-r from-indigo-500 to-purple-600 rounded-lg inline-block">
          <a
            href="http://10.130.70.10:80"
            target="_blank"
            rel="noopener noreferrer"
            className="flex items-center space-x-2 text-white hover:text-indigo-100 transition-colors"
          >
            <ExternalLink className="w-4 h-4" />
            <span className="font-semibold">Loom 3 Operating Panel</span>
            <span className="text-xs opacity-80">(10.130.70.10:80)</span>
          </a>
        </div>
      </footer>
    </div>
  );
}
