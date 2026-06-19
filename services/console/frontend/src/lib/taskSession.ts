export interface TaskSessionPointer {
  taskId: string
  lastSeenStatus: string
  selectedAt: string
  isUserPinned: boolean
}

const STORAGE_KEY = 'console.taskSession'

export function loadTaskSession(): TaskSessionPointer | null {
  const raw = window.localStorage.getItem(STORAGE_KEY)
  if (!raw) return null

  try {
    return JSON.parse(raw) as TaskSessionPointer
  } catch {
    return null
  }
}

export function saveTaskSession(pointer: TaskSessionPointer): void {
  window.localStorage.setItem(STORAGE_KEY, JSON.stringify(pointer))
}

export function clearTaskSession(): void {
  window.localStorage.removeItem(STORAGE_KEY)
}
