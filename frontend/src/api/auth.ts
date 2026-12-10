import http from './http'
import type { AuthUser } from '../utils/auth'

export interface AuthResult {
  success: boolean
  message: string
  token: string
  user: AuthUser
}

export interface RegisterPayload {
  username: string
  password: string
  real_name?: string
  phone?: string
  email?: string
}

export async function login(payload: {
  username: string
  password: string
}): Promise<AuthResult> {
  const { data } = await http.post<AuthResult>('/auth/login', payload)
  return data
}

export async function register(payload: RegisterPayload): Promise<AuthResult> {
  const { data } = await http.post<AuthResult>('/auth/register', payload)
  return data
}

export async function currentUser(): Promise<AuthUser> {
  const { data } = await http.get<AuthUser>('/auth/me')
  return data
}

export async function logout(): Promise<void> {
  await http.post('/auth/logout')
}
