export class AiraApiError extends Error {
  constructor(
    message: string,
    readonly status?: number,
    readonly details?: unknown,
  ) {
    super(message)
    this.name = 'AiraApiError'
  }
}

export class AiraContractError extends Error {
  constructor(message: string) {
    super(message)
    this.name = 'AiraContractError'
  }
}

export class WorkspaceConflictError extends Error {
  constructor(
    message: string,
    readonly paths: readonly string[],
  ) {
    super(message)
    this.name = 'WorkspaceConflictError'
  }
}
