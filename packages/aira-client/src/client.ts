import type { AiraTransport, CodeEditRequest, CodeEditResponse } from './types.js'
import { normalizeCodeEditResponse } from './contract.js'

export interface RunCodeEditOptions {
  signal?: AbortSignal
}

export class AiraClient {
  constructor(private readonly transport: AiraTransport) {}

  async runCodeEdit(
    request: CodeEditRequest,
    options: RunCodeEditOptions = {},
  ): Promise<CodeEditResponse> {
    const raw = await this.transport({
      method: 'POST',
      path: '/api/endpoints/code_edit',
      body: request,
      ...(options.signal ? { signal: options.signal } : {}),
    })
    return normalizeCodeEditResponse(raw)
  }
}
