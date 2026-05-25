'use client';

import React, { useState, useEffect, useRef, useCallback } from 'react';
import {
  Activity,
  Zap,
  RefreshCw,
  AlertCircle,
  CheckCircle,
  XCircle,
  ExternalLink,
  Thermometer,
  TrendingUp,
  BarChart3,
} from 'lucide-react';

interface PLCInput {
  bit_position: number;
  is_on: boolean;
  description: string;
  label: string;
  is_alarm: boolean;
}

interface PLCData {
  plc_name: string;
  timestamp: number;
  inputs: PLCInput[];
  input_register_value: number;
  connection_status: string;
  error_message: string | null;
  total_inputs_on: number;
  total_inputs: number;
  temp_pv: number | null;
  temp_sv: number | null;
}

interface PLCStatusResponse {
  plcs: Record<string, PLCData>;
}

interface TempStats {
  min_temp: number | null;
  avg_temp: number | null;
  max_temp: number | null;
  alert_threshold: number;
}

interface TempReading {
  temp: number;
  timestamp: number;
}

interface TempDashboardData {
  latest: {
    temp: number;
    timestamp: number;
    is_alert: boolean;
    error: string | null;
  };
  stats: TempStats;
  history: TempReading[];
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8100';
const REFRESH_INTERVAL_MS = 5000;
const LOOM_PANEL_URL = process.env.NEXT_PUBLIC_LOOM_PANEL_URL || '';
const LOOM_PANEL_LABEL = process.env.NEXT_PUBLIC_LOOM_PANEL_LABEL || '';

export default function PLCMonitorPage() {
  const [plc1Data, setPlc1Data] = useState<PLCData | null>(null);
  const [plc2Data, setPlc2Data] = useState<PLCData | null>(null);
  const [tempData, setTempData] = useState<TempDashboardData | null>(null);
  const [tempError, setTempError] = useState<string | null>(null);
  const [initialLoading, setInitialLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(true);
  const [showHistory, setShowHistory] = useState(false);
  const isFetchingRef = useRef(false);
  const timeoutRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const fetchPLCData = useCallback(async (isManualRefresh = false) => {
    if (isFetchingRef.current) return;
    isFetchingRef.current = true;

    if (isManualRefresh) {
      setRefreshing(true);
    }

    try {
      const response = await fetch(`${API_BASE_URL}/api/plc/status`);
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      const data: PLCStatusResponse = await response.json();

      setPlc1Data(data.plcs['PLC 1 - Thermal Boiler'] || null);
      setPlc2Data(data.plcs['PLC 2 - Chiller System'] || null);
      setLastUpdated(new Date());
      setError(null);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : 'Failed to fetch PLC data'
      );
    } finally {
      setInitialLoading(false);
      setRefreshing(false);
      isFetchingRef.current = false;
    }
  }, []);

  const fetchTempData = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/temperature/dashboard`);
      if (!response.ok) {
        throw new Error(`HTTP error! status: ${response.status}`);
      }
      const data: TempDashboardData = await response.json();
      setTempData(data);
      setTempError(null);
    } catch (err) {
      setTempError(
        err instanceof Error ? err.message : 'Failed to fetch temperature data'
      );
    }
  }, []);

  useEffect(() => {
    fetchPLCData();
    fetchTempData();

    if (autoRefresh) {
      const scheduleNext = () => {
        timeoutRef.current = setTimeout(async () => {
          await fetchPLCData();
          await fetchTempData();
          scheduleNext();
        }, REFRESH_INTERVAL_MS);
      };
      scheduleNext();
    }

    return () => {
      if (timeoutRef.current) {
        clearTimeout(timeoutRef.current);
      }
    };
  }, [autoRefresh, fetchPLCData, fetchTempData]);

  const formatTime = (date: Date | null) => {
    if (!date) return 'Never';
    return date.toLocaleTimeString('en-US', {
      hour12: true,
      hour: '2-digit',
      minute: '2-digit',
      second: '2-digit',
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

  const PLCPanel = ({ data }: { data: PLCData | null }) => {
    if (!data) {
      return (
        <div className="card flex items-center justify-center h-64">
          <div className="text-center">
            <RefreshCw className="w-8 h-8 animate-spin mx-auto mb-2 text-gray-400" />
            <p className="text-gray-500">
              {initialLoading ? 'Connecting...' : 'No data available'}
            </p>
          </div>
        </div>
      );
    }

    const activePercent =
      data.total_inputs > 0
        ? Math.round((data.total_inputs_on / data.total_inputs) * 100)
        : 0;

    const binaryString = Array.from({ length: 16 }, (_, i) => {
      const bit = 15 - i;
      return (data.input_register_value >> bit) & 1 ? '1' : '0';
    }).join('');

    return (
      <div className="card">
        {/* Header */}
        <div className="flex items-center justify-between mb-4">
          <div className="flex items-center space-x-3">
            <div
              className={`w-3 h-3 rounded-full ${getStatusColor(data.connection_status)} ${data.connection_status === 'connected' ? 'animate-pulse' : ''}`}
            />
            <h3 className="text-lg font-bold">{data.plc_name}</h3>
          </div>
          <div className="flex items-center space-x-2">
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
            <div className="text-2xl font-bold text-blue-600">
              {data.total_inputs_on}
            </div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Inputs ON
            </div>
          </div>
          <div className="p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
            <div className="text-2xl font-bold">{data.total_inputs}</div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Total Inputs
            </div>
          </div>
          <div className="p-3 bg-purple-50 dark:bg-purple-900/20 rounded-lg">
            <div className="text-2xl font-bold text-purple-600">
              {activePercent}%
            </div>
            <div className="text-xs text-gray-600 dark:text-gray-400">
              Active
            </div>
          </div>
        </div>

        {/* Input Register Value */}
        <div className="mb-4 p-3 bg-gray-50 dark:bg-gray-700 rounded-lg">
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">
            INPUT REGISTER
          </div>
          <div>
            <div className="text-xs text-gray-500">
              %MW0 (Inputs I0.0 - I0.15)
            </div>
            <div className="font-mono text-sm">
              0x
              {data.input_register_value
                .toString(16)
                .toUpperCase()
                .padStart(4, '0')}
            </div>
          </div>
        </div>

        {/* Input Status Grid */}
        <div>
          <div className="text-xs font-semibold text-gray-600 dark:text-gray-400 mb-2">
            INPUT STATUS
          </div>
          <div className="grid grid-cols-4 gap-2">
            {data.inputs.map((input) => {
              const isAlarmActive = input.is_alarm && input.is_on;
              const isAlarmOK = input.is_alarm && !input.is_on;
              return (
                <div
                  key={input.bit_position}
                  className={`
                    p-2 rounded-lg text-xs transition-all duration-200
                    ${isAlarmActive
                      ? 'bg-red-100 dark:bg-red-900/30 border-2 border-red-500 animate-pulse'
                      : isAlarmOK
                        ? 'bg-green-100 dark:bg-green-900/30 border-2 border-green-500'
                        : input.is_on
                          ? 'bg-green-100 dark:bg-green-900/30 border-2 border-green-500'
                          : 'bg-gray-100 dark:bg-gray-700 border-2 border-gray-300 dark:border-gray-600'
                    }
                  `}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-semibold">{input.label}</span>
                    <div
                      className={`w-2 h-2 rounded-full ${isAlarmActive ? 'bg-red-500 animate-pulse' : input.is_on ? 'bg-green-500 animate-pulse' : 'bg-gray-400'}`}
                    />
                  </div>
                  {input.description && (
                    <div
                      className={`text-xs ${isAlarmActive ? 'text-red-700 dark:text-red-300 font-semibold' : input.is_on ? 'text-green-700 dark:text-green-300' : 'text-gray-500'}`}
                    >
                      {input.description}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>

        {/* Binary View */}
        <div className="mt-4 p-3 bg-gray-900 dark:bg-black rounded-lg">
          <div className="text-xs font-semibold text-gray-400 mb-2">
            BINARY VIEW
          </div>
          <div className="space-y-1 font-mono text-xs">
            <div className="flex items-center space-x-2">
              <span className="text-gray-500">%MW0:</span>
              <span className="text-green-400">{binaryString}</span>
              <span className="text-gray-500 text-xs">(I0.15 - I0.0)</span>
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
              <h1 className="text-3xl font-bold">
                PLC Monitoring Dashboard
              </h1>
              <p className="text-gray-600 dark:text-gray-400">
                Real-time Modbus TCP monitoring &bull; Thermal Boiler &amp;
                Chiller Systems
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
                  : 'bg-gray-100 dark:bg-gray-700 text-gray-600 dark:text-gray-400'
                }
              `}
            >
              <RefreshCw className="w-4 h-4" />
              <span className="text-sm font-medium">
                {autoRefresh ? 'Auto-Refresh: ON' : 'Auto-Refresh: OFF'}
              </span>
            </button>

            {/* Manual Refresh */}
            <button
              onClick={() => fetchPLCData(true)}
              disabled={refreshing}
              className="px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700 disabled:opacity-50 flex items-center space-x-2"
            >
              <RefreshCw
                className={`w-4 h-4 ${refreshing ? 'animate-spin' : ''}`}
              />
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
          <PLCPanel data={plc1Data} />
          <PLCPanel data={plc2Data} />
        </div>

        {/* Steam Boiler Temperature */}
        {plc1Data && plc1Data.temp_pv !== null && (
          <div className="card">
            <h3 className="text-lg font-bold flex items-center mb-4">
              <Thermometer className="w-5 h-5 mr-2 text-red-500" />
              Steam Boiler Temperature
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              <div className="p-6 bg-gradient-to-br from-red-500 to-orange-500 rounded-xl text-white text-center">
                <div className="text-sm opacity-80 mb-1">Process Value (PV)</div>
                <div className="text-5xl font-bold">
                  {plc1Data.temp_pv.toFixed(1)}°C
                </div>
                <div className="text-sm opacity-70 mt-2">Current Temperature</div>
              </div>
              <div className="p-6 bg-gradient-to-br from-blue-500 to-indigo-600 rounded-xl text-white text-center">
                <div className="text-sm opacity-80 mb-1">Set Point (SV)</div>
                <div className="text-5xl font-bold">
                  {plc1Data.temp_sv !== null ? `${plc1Data.temp_sv.toFixed(1)}°C` : '—'}
                </div>
                <div className="text-sm opacity-70 mt-2">Target Temperature</div>
              </div>
            </div>
          </div>
        )}

        {/* Temperature Section */}
        <div className="card">
          <div className="flex items-center justify-between mb-4">
            <h3 className="text-lg font-bold flex items-center">
              <Thermometer className="w-5 h-5 mr-2 text-red-500" />
              Thermal Boiler Temperature
            </h3>
            {tempData && tempData.latest.is_alert && (
              <div className="flex items-center space-x-2 px-3 py-1 bg-red-100 dark:bg-red-900/30 border border-red-300 dark:border-red-700 rounded-full text-red-700 dark:text-red-300 text-sm font-semibold animate-pulse">
                <AlertCircle className="w-4 h-4" />
                <span>LOW TEMP &lt; {tempData.stats.alert_threshold}°C</span>
              </div>
            )}
          </div>

          {tempError ? (
            <div className="p-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-lg">
              <div className="flex items-center space-x-2 text-red-700 dark:text-red-300">
                <AlertCircle className="w-4 h-4" />
                <span className="text-sm">{tempError}</span>
              </div>
            </div>
          ) : tempData ? (
            <>
              {/* Current Temp + Stats */}
              <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-4">
                {/* Current Temp */}
                <div className="col-span-2 p-6 bg-gradient-to-br from-red-500 to-orange-500 rounded-xl text-white text-center">
                  <div className="text-sm opacity-80 mb-1">Current</div>
                  <div className="text-5xl font-bold">
                    {tempData.latest.temp.toFixed(1)}°C
                  </div>
                </div>
                <div className="p-4 bg-blue-50 dark:bg-blue-900/20 rounded-lg text-center">
                  <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
                    MIN (60 min)
                  </div>
                  <div className="text-2xl font-bold text-blue-600">
                    {tempData.stats.min_temp?.toFixed(1) ?? '—'}°C
                  </div>
                </div>
                <div className="p-4 bg-green-50 dark:bg-green-900/20 rounded-lg text-center">
                  <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
                    AVG (60 min)
                  </div>
                  <div className="text-2xl font-bold text-green-600">
                    {tempData.stats.avg_temp?.toFixed(1) ?? '—'}°C
                  </div>
                </div>
                <div className="p-4 bg-purple-50 dark:bg-purple-900/20 rounded-lg text-center">
                  <div className="text-xs text-gray-600 dark:text-gray-400 mb-1">
                    MAX (60 min)
                  </div>
                  <div className="text-2xl font-bold text-purple-600">
                    {tempData.stats.max_temp?.toFixed(1) ?? '—'}°C
                  </div>
                </div>
              </div>

              {/* History Chart */}
              <div>
                <button
                  onClick={() => setShowHistory(!showHistory)}
                  className="flex items-center space-x-2 text-sm text-gray-600 dark:text-gray-400 hover:text-gray-900 dark:hover:text-gray-200 mb-3"
                >
                  <BarChart3 className="w-4 h-4" />
                  <span>
                    {showHistory ? 'Hide' : 'Show'} History ({tempData.history.length} readings)
                  </span>
                  <TrendingUp
                    className={`w-4 h-4 transition-transform ${showHistory ? 'rotate-180' : ''}`}
                  />
                </button>

                {showHistory && tempData.history.length > 0 && (
                  <div className="space-y-2">
                    {/* Simple bar chart using divs */}
                    <div className="flex items-end space-x-1 h-32 bg-gray-50 dark:bg-gray-700 rounded-lg p-2">
                      {tempData.history.map((reading, i) => {
                        const maxTemp = Math.max(
                          ...tempData.history.map((r) => r.temp),
                          1
                        );
                        const height = (reading.temp / maxTemp) * 100;
                        const isAlert = reading.temp < tempData.stats.alert_threshold;
                        return (
                          <div
                            key={i}
                            className={`flex-1 rounded-t transition-all duration-200 ${isAlert
                              ? 'bg-red-400 dark:bg-red-500'
                              : 'bg-blue-400 dark:bg-blue-500'
                              }`}
                            style={{ height: `${height}%` }}
                            title={`${reading.temp.toFixed(1)}°C`}
                          />
                        );
                      })}
                    </div>
                    {/* Reading details */}
                    <div className="max-h-40 overflow-y-auto space-y-1">
                      {tempData.history.map((reading, i) => {
                        const isAlert = reading.temp < tempData.stats.alert_threshold;
                        const time = reading.timestamp
                          ? new Date(reading.timestamp * 1000).toLocaleTimeString('en-US', {
                            hour: '2-digit',
                            minute: '2-digit',
                          })
                          : '';
                        return (
                          <div
                            key={i}
                            className={`flex justify-between items-center px-3 py-1 rounded text-sm ${isAlert
                              ? 'bg-red-50 dark:bg-red-900/20 text-red-700 dark:text-red-300'
                              : 'bg-gray-50 dark:bg-gray-700'
                              }`}
                          >
                            <span className="font-mono text-xs">{time}</span>
                            <span
                              className={`font-bold ${isAlert ? 'text-red-600' : ''}`}
                            >
                              {reading.temp.toFixed(1)}°C
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            </>
          ) : (
            <div className="flex items-center justify-center h-32">
              <RefreshCw className="w-6 h-6 animate-spin text-gray-400" />
              <span className="ml-2 text-gray-500">Loading temperature...</span>
            </div>
          )}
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
                {(plc1Data?.total_inputs_on || 0) +
                  (plc2Data?.total_inputs_on || 0)}
              </div>
              <div className="text-sm opacity-80">Total Active Inputs</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-green-500 to-green-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc1Data?.connection_status === 'connected' &&
                  plc2Data?.connection_status === 'connected'
                  ? '2/2'
                  : plc1Data?.connection_status === 'connected' ||
                    plc2Data?.connection_status === 'connected'
                    ? '1/2'
                    : '0/2'}
              </div>
              <div className="text-sm opacity-80">PLCs Connected</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-purple-500 to-purple-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc1Data?.total_inputs_on || 0}
              </div>
              <div className="text-sm opacity-80">Thermal Boiler Active</div>
            </div>
            <div className="p-4 bg-gradient-to-br from-orange-500 to-orange-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {plc2Data?.total_inputs_on || 0}
              </div>
              <div className="text-sm opacity-80">
                Chiller System Active
              </div>
            </div>
            <div className="p-4 bg-gradient-to-br from-red-500 to-red-600 rounded-lg text-white">
              <div className="text-3xl font-bold">
                {tempData?.latest.temp?.toFixed(1) ?? '—'}°C
              </div>
              <div className="text-sm opacity-80">Thermal Boiler Temp</div>
            </div>
            {plc1Data?.temp_pv !== null && plc1Data?.temp_pv !== undefined && (
              <div className="p-4 bg-gradient-to-br from-amber-500 to-orange-600 rounded-lg text-white">
                <div className="text-3xl font-bold">
                  {plc1Data.temp_pv.toFixed(1)}°C
                </div>
                <div className="text-sm opacity-80">Steam Boiler Temp</div>
              </div>
            )}
          </div>
        </div>
      </main>

      {/* Footer */}
      <footer className="mt-8 text-center text-sm text-gray-500 dark:text-gray-400">
        <p>PLC Monitoring Dashboard &bull; Modbus TCP Protocol</p>
        {LOOM_PANEL_URL && (
          <div className="mt-4 p-4 bg-gradient-to-r from-indigo-500 to-purple-600 rounded-lg inline-block">
            <a
              href={LOOM_PANEL_URL}
              target="_blank"
              rel="noopener noreferrer"
              className="flex items-center space-x-2 text-white hover:text-indigo-100 transition-colors"
            >
              <ExternalLink className="w-4 h-4" />
              <span className="font-semibold">
                {LOOM_PANEL_LABEL || 'Operating Panel'}
              </span>
            </a>
          </div>
        )}
      </footer>
    </div>
  );
}
