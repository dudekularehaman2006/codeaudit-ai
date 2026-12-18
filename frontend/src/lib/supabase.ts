import { createClient, type SupabaseClient } from "@supabase/supabase-js"; // Official Supabase JS SDK

// Read Supabase credentials from Vite build-time environment variables
const supabaseUrl = import.meta.env.VITE_SUPABASE_URL?.trim() ?? "";
const supabaseAnonKey = import.meta.env.VITE_SUPABASE_ANON_KEY?.trim() ?? "";

// Flag indicating whether real Supabase Auth is configured (vs Demo Mode)
export const isSupabaseConfigured = Boolean(supabaseUrl && supabaseAnonKey);

// Lazily create Supabase client only when URL & anon key are both present
export const supabase: SupabaseClient | null = isSupabaseConfigured
  ? createClient(supabaseUrl, supabaseAnonKey)
  : null;
