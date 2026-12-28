// Copyright © 2026 Mochisoft OÜ
// SPDX-License-Identifier: AGPL-3.0-only
// This file is part of Mochi, licensed under the GNU AGPL v3 with the
// Mochi Application Interface Exception - see license.txt and license-exception.md.

// The weather the GI 275 could be sent, by satellite or from the ground (147 to 168):
// what there is of each, and what its symbols and colours stand for. Air sends none, so
// each is listed as never received.

export type Service = 'SXM WX' | 'FIS-B WX'
export const PRODUCTS: Record<Service, readonly string[]> = {
  'SXM WX': ['AIREPs', 'AIRMETs', 'Cell Movement', 'Cloud Tops', 'County Warnings', 'Cyclone', 'Echo Tops', 'Freezing Levels', 'Icing', 'Lightning', 'METARs', 'NEXRAD', 'PIREPs', 'SIGMETs', 'TFRs', 'Turbulence', 'Winds Aloft'],
  'FIS-B WX': ['AIRMETs', 'Center WX ADVSY', 'Cloud Tops', 'G-AIRMETs', 'Icing', 'Lightning', 'METARs', 'NEXRAD', 'PIREPs', 'SIGMETs', 'TFRs', 'Turbulence', 'Winds Aloft'],
}
// ALOFT are those drawn for one height, which the small knob then sets (157).
export const ALOFT: readonly string[] = ['Winds Aloft', 'Icing', 'Turbulence']
export const SOURCES: Record<Service, readonly string[]> = { 'SXM WX': ['Composite', 'Base'], 'FIS-B WX': ['Regional', 'CONUS', 'Combined'] } // (160)
export const TIMED: Record<string, string> = { AIREPs: 'AIREP', AIRMETs: 'AIRMET', 'Cell Movement': 'Cell MVMT', 'Cloud Tops': 'Cloud Top', 'County Warnings': 'County Warning', 'Echo Tops': 'Echo Top', 'Freezing Levels': 'Freezing Level', METARs: 'METAR', PIREPs: 'PIREP', SIGMETs: 'SIGMET', TFRs: 'TFR', 'Center WX ADVSY': 'CWA', 'G-AIRMETs': 'G-AIRMET' }
export const ADVISED: readonly string[] = ['Icing', 'Turbulence', 'IFR', 'MTN OBSCR', 'Surface Winds'] // (154)
export const COUNTY: readonly string[] = ['Tornado', 'Severe TSTM', 'Flood'] // (164)
export const HOURS: readonly string[] = ['Off', 'Current', '12 Hour', '24 Hour', '36 Hour', '48 Hour'] // (165)
export const FORECASTS = ['Off', 'Current (Auto)', 'All Forecasts'] as const // (155)

// The legend's colours, read off the guide's pictures and tables (150 to 166).
const RAIN = [['Light', '#0a8f1c'], ['Moderate', '#f2e21a'], ['Heavy', '#f28a14'], ['Extreme', '#d8121a']] as const
export const LEGEND: Record<string, readonly (readonly [string, string])[]> = {
  NEXRAD: [['Rain: Light', RAIN[0][1]], ['Rain: Moderate', RAIN[1][1]], ['Rain: Heavy', RAIN[2][1]], ['Rain: Extreme', RAIN[3][1]], ['Mix', '#e79ae0'], ['Snow', '#dfe9f5'], ['No Radar Coverage', '#6d5f86']],
  METARs: [['VFR', '#23a7e8'], ['Marginal VFR', '#1f9c2c'], ['IFR', '#f0d51c'], ['Low IFR', '#e0201a'], ['Unknown', '#8b939c']],
  AIRMETs: [['Icing', '#35c3e6'], ['Turbulence', '#f0a024'], ['IFR', '#d64fd0'], ['MTN OBSCR', '#e0408f'], ['Surface Winds', '#3fd04a']],
  'G-AIRMETs': [['Icing', '#35c3e6'], ['Turbulence', '#f0a024'], ['IFR', '#d64fd0'], ['MTN OBSCR', '#ff2f8a'], ['SRFC Winds', '#46d838'], ['LL WNDSHR', '#8a4a30'], ['FRZ Level', '#3b57c8']],
  SIGMETs: [['SIGMET', '#ffe800']],
  'Center WX ADVSY': [['CWA', '#7fd4ff']],
  TFRs: [['TFR', '#ffc81a']],
  PIREPs: [['Routine', '#3d74e0'], ['Urgent', '#ffe800']],
  AIREPs: [['AIREP', '#3d74e0']],
  Lightning: [['Strike', '#ffe800'], ['3 Strikes', '#ffe800'], ['5+ Strikes', '#ffe800'], ['Polarity', '#f0a024']],
  'Cloud Tops': [['5000FT', '#4a5054'], ['20000FT', '#7d878c'], ['35000FT', '#aeb8bd'], ['50000FT', '#e8eef0']],
  'Echo Tops': [['5000FT', '#2b4f8a'], ['20000FT', '#3f8fc0'], ['35000FT', '#7fc49a'], ['50000FT', '#d8d060']],
  'Cell Movement': [['Storm Cell', '#f08018']],
  'Freezing Levels': [['2000FT', '#8a5fc0'], ['4000FT', '#35a8e0'], ['6000FT', '#a8dff0'], ['8000FT', '#7fc84a'], ['10000FT', '#f0e030']],
  Icing: [['Trace', '#a0d8b8'], ['Light', '#50a4b4'], ['Moderate', '#1f689c'], ['Heavy', '#004e68'], ['SLD Threat', '#e02a50']],
  Turbulence: [['Light', '#5fa8d8'], ['Moderate', '#f0c030'], ['Severe', '#f07818'], ['Extreme', '#d02020']],
  'Winds Aloft': [['5 KT', '#ffffff'], ['10 KT', '#ffffff'], ['50 KT', '#ffffff']],
  'County Warnings': [['Tornado', '#e02020'], ['Severe TSTM', '#f0c020'], ['Flood', '#2fb040']],
  Cyclone: [['Projected Path', '#ff4a1f']],
  'Surface Analysis': [['Cold Front', '#2f6fe0'], ['Warm Front', '#e03030'], ['Occluded', '#b050d0'], ['Stationary', '#a08040'], ['Trough', '#e09030']],
  'City Forecast': [['High', '#f05030'], ['Low', '#50a0f0']],
}
