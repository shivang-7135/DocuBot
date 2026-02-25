const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000';

export interface AgentThought {
  agent: string;
  content: string;
}

export interface ChatResponse {
  answer: string;
  sources: string[];
  context_used: string;
  thoughts?: AgentThought[];
}

export interface StreamChunk {
  type: 'thought' | 'answer' | 'error';
  agent?: string;
  content: string;
  sources?: string[];
  context_used?: string;
}

export interface UploadResponse {
  success: boolean;
  filename: string;
  chunks_created: number;
}

export const api = {
  async chat(message: string, sourceFilter?: string, summaryMode?: boolean): Promise<ChatResponse> {
    const response = await fetch(`${API_URL}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ 
        message,
        source_filter: sourceFilter,
        summary_mode: summaryMode
      }),
    });
    
    if (!response.ok) {
      throw new Error('Chat request failed');
    }
    
    return response.json();
  },

  async *chatStream(message: string, sourceFilter?: string, summaryMode?: boolean): AsyncGenerator<StreamChunk> {
    const response = await fetch(`${API_URL}/api/chat/stream`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ 
        message,
        source_filter: sourceFilter,
        summary_mode: summaryMode
      }),
    });

    if (!response.ok) {
      throw new Error('Stream request failed');
    }

    const reader = response.body?.getReader();
    const decoder = new TextDecoder();

    if (!reader) {
      throw new Error('No reader available');
    }

    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const data = line.slice(6);
          try {
            const chunk = JSON.parse(data) as StreamChunk;
            yield chunk;
          } catch (e) {
            console.error('Failed to parse SSE data:', e);
          }
        }
      }
    }
  },

  async uploadPDF(file: File): Promise<UploadResponse> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await fetch(`${API_URL}/api/upload`, {
      method: 'POST',
      body: formData,
    });

    if (!response.ok) {
      throw new Error('Upload failed');
    }

    return response.json();
  },

  async clearCache(): Promise<{ success: boolean; files_deleted: number; summaries_deleted: number; message: string }> {
    const response = await fetch(`${API_URL}/api/clear-cache`, {
      method: 'POST',
    });

    if (!response.ok) {
      throw new Error('Clear cache failed');
    }

    return response.json();
  },

  async listDocuments(): Promise<{ success: boolean; documents: Array<{ filename: string; chunks: number; size: number; uploaded_at: number }>; count: number }> {
    const response = await fetch(`${API_URL}/api/documents`, {
      method: 'GET',
    });

    if (!response.ok) {
      throw new Error('List documents failed');
    }

    return response.json();
  },
};
