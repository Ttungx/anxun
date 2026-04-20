import { beforeEach, describe, expect, it } from 'vitest'
import { clearTaskSession, loadTaskSession, saveTaskSession } from './taskSession'

describe('taskSession', () => {
  beforeEach(() => {
    clearTaskSession()
  })

  it('prefers a pinned unfinished task on reload', () => {
    saveTaskSession({
      taskId: 'task-2',
      lastSeenStatus: 'active',
      selectedAt: '2026-04-20T15:00:00Z',
      isUserPinned: true,
    })

    expect(loadTaskSession()?.taskId).toBe('task-2')
  })
})
