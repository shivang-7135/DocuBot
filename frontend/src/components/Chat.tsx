import React, { useState, useRef, useEffect } from 'react';
import { api } from '../services/api';

interface AgentThought {
  agent: string;
  content: string;
}

interface Message {
  role: 'user' | 'assistant';
  content: string;
  sources?: string[];
  thoughts?: AgentThought[];
  showThoughts?: boolean;
}

interface UploadedFile {
  name: string;
  chunks: number;
  timestamp: Date;
}

export const Chat: React.FC = () => {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadedFiles, setUploadedFiles] = useState<UploadedFile[]>([]);
  const [showSidebar, setShowSidebar] = useState(true);
  const [sourceFilter, setSourceFilter] = useState<string>('all');
  const [queryMode, setQueryMode] = useState<'compare' | 'summarize' | null>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const lastUserMessageRef = useRef<HTMLDivElement>(null);

  const scrollToLastUserMessage = () => {
    // Scroll to show the last user message at the top
    lastUserMessageRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  useEffect(() => {
    // Only scroll when a new message pair is added (user + assistant)
    if (messages.length >= 2) {
      const lastMsg = messages[messages.length - 1];
      const secondLastMsg = messages[messages.length - 2];
      
      // If we have a user message followed by assistant message, scroll to user message
      if (secondLastMsg.role === 'user' && lastMsg.role === 'assistant') {
        setTimeout(() => scrollToLastUserMessage(), 100);
      }
    }
  }, [messages]);

  // Load existing documents on mount
  useEffect(() => {
    const loadExistingDocuments = async () => {
      try {
        const result = await api.listDocuments();
        if (result.success && result.documents.length > 0) {
          const files = result.documents.map(doc => ({
            name: doc.filename,
            chunks: doc.chunks,
            timestamp: new Date(doc.uploaded_at * 1000)
          }));
          setUploadedFiles(files);
        }
      } catch (error) {
        console.error('Failed to load existing documents:', error);
      }
    };

    loadExistingDocuments();
  }, []);

  // Enhanced markdown parser for financial content with table support
  const parseMarkdown = (text: string) => {
    // First, detect and parse tables
    const tableRegex = /\|(.+)\|\n\|[-:\s|]+\|\n((?:\|.+\|\n?)+)/g;
    
    text = text.replace(tableRegex, (_match, headerRow, bodyRows) => {
      // Parse header
      const headers = headerRow.split('|').map((h: string) => h.trim()).filter((h: string) => h);
      
      // Parse body rows
      const rows = bodyRows.trim().split('\n').map((row: string) => 
        row.split('|').map((cell: string) => cell.trim()).filter((cell: string) => cell)
      );
      
      // Build HTML table
      let tableHtml = '<table style="width: 100%; border-collapse: collapse; margin: 20px 0; background: white; box-shadow: 0 1px 3px rgba(0,0,0,0.1); border-radius: 8px; overflow: hidden;">';
      
      // Header
      tableHtml += '<thead><tr style="background: linear-gradient(to right, #4285f4, #5a9fd4);">';
      headers.forEach((header: string) => {
        tableHtml += `<th style="padding: 14px 16px; text-align: left; font-weight: 600; font-size: 14px; color: white; border-bottom: 2px solid #1967d2;">${header}</th>`;
      });
      tableHtml += '</tr></thead>';
      
      // Body
      tableHtml += '<tbody>';
      rows.forEach((row: string[], idx: number) => {
        const bgColor = idx % 2 === 0 ? '#fafafa' : '#ffffff';
        tableHtml += `<tr style="background: ${bgColor}; transition: background 0.2s;" onmouseover="this.style.background='#f1f3f4'" onmouseout="this.style.background='${bgColor}'">`;
        row.forEach((cell: string) => {
          tableHtml += `<td style="padding: 12px 16px; border-bottom: 1px solid #e8eaed; font-size: 13px; color: #3c4043; line-height: 1.6;">${cell}</td>`;
        });
        tableHtml += '</tr>';
      });
      tableHtml += '</tbody></table>';
      
      return tableHtml;
    });
    
    return text
      // Bold: **text** or __text__
      .replace(/\*\*(.+?)\*\*/g, '<strong style="color: #202124; font-weight: 600;">$1</strong>')
      .replace(/__(.+?)__/g, '<strong style="color: #202124; font-weight: 600;">$1</strong>')
      // Italic: *text* or _text_
      .replace(/\*(.+?)\*/g, '<em>$1</em>')
      .replace(/_(.+?)_/g, '<em>$1</em>')
      // Code: `code`
      .replace(/`(.+?)`/g, '<code style="background: #fafafa; padding: 3px 8px; border-radius: 4px; font-family: \'Roboto Mono\', monospace; font-size: 0.9em; color: #1967d2; border: 1px solid #e8eaed;">$1</code>')
      // Headings with better spacing (must process from most specific to least)
      .replace(/^#### (.+)$/gm, '<h4 style="font-size: 1.05em; font-weight: 600; margin: 16px 0 8px 0; color: #202124; line-height: 1.4;">$1</h4>')
      .replace(/^### (.+)$/gm, '<h3 style="font-size: 1.15em; font-weight: 600; margin: 20px 0 10px 0; color: #202124; line-height: 1.4;">$1</h3>')
      .replace(/^## (.+)$/gm, '<h2 style="font-size: 1.3em; font-weight: 600; margin: 24px 0 12px 0; color: #202124; line-height: 1.4;">$1</h2>')
      .replace(/^# (.+)$/gm, '<h1 style="font-size: 1.5em; font-weight: 600; margin: 28px 0 14px 0; color: #202124; line-height: 1.3;">$1</h1>')
      // Bullet points with better styling
      .replace(/^[•\-\*] (.+)$/gm, '<li style="margin-left: 20px; margin-bottom: 6px; line-height: 1.6; color: #3c4043;">$1</li>')
      // Line breaks
      .replace(/\n/g, '<br/>');
  };

  const handleSend = async () => {
    if (!input.trim()) return;

    // Modify query based on selected mode
    let queryText = input.trim();
    if (queryMode === 'summarize') {
      // Prefix with summarize keyword to trigger summary mode
      queryText = `Summarize: ${queryText}`;
    } else if (queryMode === 'compare') {
      // Prefix with compare keyword to trigger comparison mode
      queryText = `Compare: ${queryText}`;
    }

    const userMessage: Message = { role: 'user', content: input };
    setMessages(prev => [...prev, userMessage]);
    setInput('');
    setQueryMode(null); // Reset mode after sending
    setLoading(true);

    // Create placeholder message for streaming thoughts
    const thinkingMessage: Message = {
      role: 'assistant',
      content: '',
      thoughts: [],
      showThoughts: false,
    };
    setMessages(prev => [...prev, thinkingMessage]);

    try {
      const thoughts: AgentThought[] = [];
      let finalAnswer = '';
      let finalSources: string[] = [];

      // Stream responses - use the modified queryText
      for await (const chunk of api.chatStream(queryText, sourceFilter !== 'all' ? sourceFilter : undefined)) {
        if (chunk.type === 'thought') {
          thoughts.push({ agent: chunk.agent || 'system', content: chunk.content });
          // Update message with new thought
          setMessages(prev => {
            const newMessages = [...prev];
            const lastMsg = newMessages[newMessages.length - 1];
            lastMsg.thoughts = [...thoughts];
            return newMessages;
          });
        } else if (chunk.type === 'answer') {
          finalAnswer = chunk.content;
          finalSources = chunk.sources || [];
        } else if (chunk.type === 'error') {
          throw new Error(chunk.content);
        }
      }

      // Update with final answer
      setMessages(prev => {
        const newMessages = [...prev];
        const lastMsg = newMessages[newMessages.length - 1];
        lastMsg.content = finalAnswer;
        lastMsg.sources = finalSources;
        return newMessages;
      });
    } catch (error) {
      setMessages(prev => {
        const newMessages = [...prev];
        newMessages[newMessages.length - 1] = {
          role: 'assistant',
          content: 'Error: ' + (error as Error).message,
        };
        return newMessages;
      });
    } finally {
      setLoading(false);
    }
  };

  const handleUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const files = e.target.files;
    if (!files || files.length === 0) return;

    setUploading(true);
    
    // Process files sequentially
    for (let i = 0; i < files.length; i++) {
      const file = files[i];
      setUploadProgress(0);
      
      try {
        // Simulate upload progress
        const progressInterval = setInterval(() => {
          setUploadProgress(prev => {
            if (prev >= 90) {
              clearInterval(progressInterval);
              return 90;
            }
            return prev + 10;
          });
        }, 200);

        const result = await api.uploadPDF(file);
        
        clearInterval(progressInterval);
        setUploadProgress(100);
        
        // Add to uploaded files list
        setUploadedFiles(prev => [...prev, {
          name: result.filename,
          chunks: result.chunks_created,
          timestamp: new Date()
        }]);
        
        // Brief delay before next file
        await new Promise(resolve => setTimeout(resolve, 500));
        
      } catch (error) {
        setMessages(prev => [...prev, {
          role: 'assistant',
          content: `❌ Upload failed for "${file.name}": ${(error as Error).message}`,
        }]);
      }
    }
    
    setUploadProgress(0);
    setUploading(false);
    e.target.value = ''; // Reset input
  };

  const handleExampleQuestion = (question: string) => {
    setInput(question);
  };

  const handleClearCache = async () => {
    const confirmed = window.confirm(
      '⚠️ Are you sure you want to clear all uploaded files and indexes?\n\nThis will permanently delete:\n• All uploaded PDF files\n• All FAISS indexes\n• All document summaries\n\nThis action cannot be undone.'
    );
    
    if (!confirmed) return;
    
    setLoading(true);
    try {
      const result = await api.clearCache();
      
      // Clear local state
      setUploadedFiles([]);
      setSourceFilter('all');
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `✅ ${result.message}`,
      }]);
    } catch (error) {
      setMessages(prev => [...prev, {
        role: 'assistant',
        content: `❌ Clear cache failed: ${(error as Error).message}`,
      }]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{ 
      display: 'flex',
      height: '100vh',
      overflow: 'hidden',
      background: '#fafafa',
      fontFamily: "'Google Sans', 'Segoe UI', Tahoma, sans-serif"
    }}>
      {/* Sidebar */}
      <div style={{
        width: showSidebar ? '300px' : '0',
        background: 'white',
        borderRight: '1px solid #e8eaed',
        transition: 'width 0.3s ease',
        overflow: 'hidden',
        display: 'flex',
        flexDirection: 'column',
        position: 'fixed',
        left: 0,
        top: 0,
        bottom: 0,
        height: '100vh',
        zIndex: 100
      }}>
        {/* Filter and Summary Controls - TOP */}
        <div style={{ 
          padding: '20px', 
          borderBottom: '1px solid #e8eaed',
          background: 'linear-gradient(to bottom, #fafafa, white)'
        }}>
          <div style={{ marginBottom: '16px' }}>
            <label style={{ 
              display: 'block', 
              fontSize: '11px', 
              fontWeight: 600, 
              color: '#5f6368',
              marginBottom: '8px',
              textTransform: 'uppercase',
              letterSpacing: '0.8px'
            }}>
              🎯 Report Filter
            </label>
            <select
              value={sourceFilter}
              onChange={(e) => setSourceFilter(e.target.value)}
              style={{
                width: '100%',
                padding: '10px 12px',
                fontSize: '13px',
                border: '2px solid #dadce0',
                borderRadius: '8px',
                background: 'white',
                color: '#3c4043',
                cursor: 'pointer',
                outline: 'none',
                transition: 'all 0.2s',
                fontWeight: 500
              }}
              onFocus={(e) => {
                e.currentTarget.style.borderColor = '#4285f4';
                e.currentTarget.style.boxShadow = '0 0 0 3px rgba(66, 133, 244, 0.1)';
              }}
              onBlur={(e) => {
                e.currentTarget.style.borderColor = '#dadce0';
                e.currentTarget.style.boxShadow = 'none';
              }}
            >
              <option value="all">All Documents</option>
              {uploadedFiles.map((file, idx) => (
                <option key={idx} value={file.name}>{file.name}</option>
              ))}
            </select>
            {sourceFilter !== 'all' && (
              <div style={{ 
                marginTop: '8px',
                padding: '8px 12px',
                background: '#e8f0fe',
                borderRadius: '6px',
                fontSize: '11px',
                color: '#1967d2',
                display: 'flex',
                alignItems: 'center',
                gap: '8px'
              }}>
                <span>🎯</span>
                <span style={{ flex: 1, fontWeight: 500 }}>Active: {sourceFilter}</span>
                <button
                  onClick={() => setSourceFilter('all')}
                  style={{
                    background: 'transparent',
                    border: 'none',
                    cursor: 'pointer',
                    fontSize: '16px',
                    padding: '0 4px',
                    color: '#1967d2',
                    lineHeight: 1
                  }}
                  title="Clear filter"
                >
                  ✕
                </button>
              </div>
            )}
          </div>
        </div>

        {/* Uploaded Files Section */}
        <div style={{ padding: '16px 20px', borderBottom: '1px solid #e8eaed', background: 'white' }}>
          <h3 style={{ 
            margin: '0 0 4px 0', 
            fontSize: '14px', 
            fontWeight: 600, 
            color: '#202124',
            letterSpacing: '0.3px'
          }}>
            📁 Uploaded Documents
          </h3>
          <p style={{ margin: 0, fontSize: '11px', color: '#5f6368', fontWeight: 500 }}>
            {uploadedFiles.length} {uploadedFiles.length === 1 ? 'file' : 'files'} indexed
          </p>
        </div>
        
        <div style={{ flex: 1, overflowY: 'auto', overflowX: 'hidden', padding: '12px' }}>
          {uploadedFiles.length === 0 ? (
            <div style={{ 
              padding: '40px 20px', 
              textAlign: 'center', 
              color: '#5f6368', 
              fontSize: '13px',
              lineHeight: 1.6
            }}>
              <div style={{ fontSize: '48px', marginBottom: '12px', opacity: 0.5 }}>📄</div>
              <div style={{ fontWeight: 500, marginBottom: '4px' }}>No files uploaded yet</div>
              <div style={{ fontSize: '12px' }}>Upload a PDF to get started</div>
            </div>
          ) : (
            uploadedFiles.map((file, idx) => (
              <div key={idx} style={{
                background: '#fafafa',
                borderRadius: '10px',
                padding: '12px',
                marginBottom: '8px',
                border: '1px solid #e8eaed',
                animation: 'slideIn 0.3s ease-out',
                transition: 'all 0.2s'
              }}
              onMouseEnter={(e) => {
                e.currentTarget.style.background = '#f1f3f4';
                e.currentTarget.style.borderColor = '#dadce0';
              }}
              onMouseLeave={(e) => {
                e.currentTarget.style.background = '#fafafa';
                e.currentTarget.style.borderColor = '#e8eaed';
              }}>
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: '10px' }}>
                  <span style={{ fontSize: '20px', lineHeight: 1 }}>📄</span>
                  <div style={{ flex: 1, minWidth: 0 }}>
                    <div style={{ 
                      fontSize: '13px', 
                      fontWeight: 600, 
                      color: '#202124', 
                      wordBreak: 'break-word',
                      marginBottom: '6px',
                      lineHeight: 1.3
                    }}>
                      {file.name}
                    </div>
                    <div style={{ 
                      fontSize: '11px', 
                      color: '#188038',
                      display: 'flex',
                      alignItems: 'center',
                      gap: '4px',
                      marginBottom: '4px',
                      fontWeight: 500
                    }}>
                      <span>✓</span>
                      <span>{file.chunks} chunks</span>
                    </div>
                    <div style={{ fontSize: '10px', color: '#5f6368' }}>
                      {file.timestamp.toLocaleString()}
                    </div>
                  </div>
                </div>
              </div>
            ))
          )}
        </div>
      </div>

      {/* Main Content */}
      <div style={{ 
        flex: 1, 
        display: 'flex', 
        flexDirection: 'column',
        marginLeft: showSidebar ? '300px' : '0',
        transition: 'margin-left 0.3s ease',
        height: '100vh',
        overflow: 'hidden',
        position: 'relative'
      }}>
      {/* Gemini-style Header */}
      <div style={{ 
        position: 'fixed',
        top: 0,
        left: showSidebar ? '300px' : '0',
        right: 0,
        background: 'white',
        borderBottom: '1px solid #e8eaed',
        padding: '16px 24px',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'space-between',
        zIndex: 100,
        transition: 'left 0.3s ease'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <button
            onClick={() => setShowSidebar(!showSidebar)}
            style={{
              background: 'transparent',
              border: 'none',
              fontSize: '20px',
              cursor: 'pointer',
              padding: '8px',
              borderRadius: '50%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#5f6368',
              transition: 'background 0.2s'
            }}
            onMouseEnter={(e) => e.currentTarget.style.background = '#f1f3f4'}
            onMouseLeave={(e) => e.currentTarget.style.background = 'transparent'}
          >
            ☰
          </button>
          <div style={{ 
            fontSize: '24px',
            fontWeight: '500',
            background: 'linear-gradient(45deg, #4285f4, #9334e9)',
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
            backgroundClip: 'text'
          }}>
            📝 Document Detailer
          </div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
          <label style={{ 
            padding: '8px 16px',
            background: uploading ? '#e8eaed' : '#f1f3f4',
            borderRadius: '20px',
            cursor: uploading ? 'not-allowed' : 'pointer',
            fontSize: '14px',
            fontWeight: '500',
            color: '#3c4043',
            display: 'flex',
            alignItems: 'center',
            gap: '8px',
            transition: 'all 0.2s',
            position: 'relative',
            overflow: 'hidden'
          }}
          onMouseEnter={(e) => {
            if (!uploading) e.currentTarget.style.background = '#e8eaed';
          }}
          onMouseLeave={(e) => {
            if (!uploading) e.currentTarget.style.background = '#f1f3f4';
          }}>
            {uploading && uploadProgress > 0 && (
              <div style={{
                position: 'absolute',
                left: 0,
                top: 0,
                height: '100%',
                width: `${uploadProgress}%`,
                background: 'linear-gradient(90deg, rgba(66, 133, 244, 0.2), rgba(147, 52, 233, 0.2))',
                transition: 'width 0.3s ease-out',
                zIndex: 0
              }}></div>
            )}
            <input
              type="file"
              accept=".pdf"
              onChange={handleUpload}
              disabled={uploading}
              multiple
              style={{ display: 'none' }}
            />
            <span style={{ position: 'relative', zIndex: 1 }}>
              📎 {uploading ? `Uploading ${uploadProgress}%` : 'Upload PDF(s)'}
            </span>
          </label>
          {uploadedFiles.length > 0 && (
            <div style={{ 
              padding: '8px 12px',
              background: '#e8f0fe',
              borderRadius: '16px',
              fontSize: '13px',
              color: '#1967d2',
              fontWeight: '500'
            }}>
              {uploadedFiles.length} file{uploadedFiles.length > 1 ? 's' : ''} indexed
            </div>
          )}
          {uploadedFiles.length > 0 && (
            <button
              onClick={handleClearCache}
              disabled={loading}
              style={{
                padding: '8px 16px',
                background: loading ? '#e8eaed' : '#fef7e0',
                borderRadius: '20px',
                border: 'none',
                cursor: loading ? 'not-allowed' : 'pointer',
                fontSize: '14px',
                fontWeight: '500',
                color: '#ea8600',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                transition: 'all 0.2s'
              }}
              onMouseEnter={(e) => {
                if (!loading) {
                  e.currentTarget.style.background = '#fce8b2';
                }
              }}
              onMouseLeave={(e) => {
                if (!loading) {
                  e.currentTarget.style.background = '#fef7e0';
                }
              }}
              title="Clear all uploaded files and indexes"
            >
              🗑️ Clear Cache
            </button>
          )}
        </div>
      </div>

      {/* Main Chat Container */}
      <div style={{ 
        width: '100%',
        maxWidth: '900px',
        margin: '0 auto',
        padding: '32px 24px',
        paddingTop: '100px',
        paddingBottom: '200px',
        flex: 1,
        overflowY: 'auto',
        overflowX: 'hidden'
      }}>
        {/* Welcome Screen */}
        {messages.length === 0 && (
          <div style={{ 
            textAlign: 'center',
            padding: '80px 20px',
            animation: 'fadeIn 0.6s ease-out'
          }}>
            <div style={{ 
              fontSize: '64px',
              marginBottom: '24px',
              background: 'linear-gradient(45deg, #4285f4, #9334e9, #ea4335)',
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              backgroundClip: 'text',
              fontWeight: '600'
            }}>
              Hello
            </div>
            <h2 style={{ 
              fontSize: '32px',
              color: '#3c4043',
              margin: '0 0 16px 0',
              fontWeight: '400'
            }}>
              How can I help you today?
            </h2>
            <p style={{ 
              fontSize: '16px',
              color: '#5f6368',
              margin: '0 0 48px 0'
            }}>
              {uploadedFiles.length === 0 
                ? 'Upload a PDF document to get started'
                : 'Ask me anything about your documents'}
            </p>

            {/* Example Prompts */}
            {uploadedFiles.length > 0 && (
              <div style={{ 
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
                gap: '16px',
                maxWidth: '800px',
                margin: '0 auto'
              }}>
                {[
                  { icon: '🎯', text: 'What are the key recommendations?' },
                  { icon: '📈', text: 'What are the equity recommendations?' },
                  { icon: '💰', text: 'What are the fixed income recommendations?' },
                  { icon: '🔄', text: 'What are the multi-asset recommendations?' },
                ].map((prompt, idx) => (
                  <button
                    key={idx}
                    onClick={() => handleExampleQuestion(prompt.text)}
                    style={{
                      padding: '20px',
                      background: 'white',
                      border: '1px solid #e8eaed',
                      borderRadius: '16px',
                      cursor: 'pointer',
                      fontSize: '14px',
                      color: '#3c4043',
                      textAlign: 'left',
                      transition: 'all 0.2s',
                      boxShadow: '0 1px 2px rgba(0,0,0,0.05)'
                    }}
                    onMouseEnter={(e) => {
                      e.currentTarget.style.boxShadow = '0 4px 12px rgba(0,0,0,0.1)';
                      e.currentTarget.style.borderColor = '#4285f4';
                    }}
                    onMouseLeave={(e) => {
                      e.currentTarget.style.boxShadow = '0 1px 2px rgba(0,0,0,0.05)';
                      e.currentTarget.style.borderColor = '#e8eaed';
                    }}
                  >
                    <div style={{ fontSize: '24px', marginBottom: '8px' }}>{prompt.icon}</div>
                    {prompt.text}
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {/* Messages */}
        {messages.map((msg, idx) => (
          <div
            key={idx}
            ref={msg.role === 'user' && idx === messages.length - 2 ? lastUserMessageRef : null}
            style={{
              marginBottom: '32px',
              animation: 'fadeIn 0.4s ease-out'
            }}
          >
            {/* User Message */}
            {msg.role === 'user' && (
              <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-start', justifyContent: 'flex-end' }}>
                <div style={{ 
                  maxWidth: '75%',
                  padding: '14px 18px',
                  fontSize: '16px',
                  color: '#ffffff',
                  lineHeight: '1.6',
                  background: '#3c4043',
                  borderRadius: '20px',
                  borderBottomRightRadius: '4px'
                }}>
                  {msg.content}
                </div>
              </div>
            )}

            {/* Assistant Message */}
            {msg.role === 'assistant' && (
              <div style={{ display: 'flex', gap: '12px', alignItems: 'flex-start' }}>
                <div style={{ 
                  width: '32px',
                  height: '32px',
                  borderRadius: '50%',
                  background: 'linear-gradient(45deg, #4285f4, #9334e9)',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '16px',
                  flexShrink: 0
                }}>
                  🤖
                </div>
                <div style={{ flex: 1 }}>
                  {/* Agent Thoughts - Collapsible */}
                  {msg.thoughts && msg.thoughts.length > 0 && (
                    <div style={{ 
                      marginBottom: '16px',
                      border: '1px solid #e8eaed',
                      borderRadius: '12px',
                      overflow: 'hidden'
                    }}>
                      <button
                        onClick={() => {
                          setMessages(prev => prev.map((m, i) => 
                            i === idx ? { ...m, showThoughts: !m.showThoughts } : m
                          ));
                        }}
                        style={{ 
                          width: '100%',
                          padding: '12px 16px',
                          background: '#fafafa',
                          border: 'none',
                          cursor: 'pointer',
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          fontWeight: '500',
                          fontSize: '13px',
                          color: '#1967d2',
                          transition: 'background 0.2s'
                        }}
                        onMouseEnter={(e) => e.currentTarget.style.background = '#e8eaed'}
                        onMouseLeave={(e) => e.currentTarget.style.background = '#f8f9fa'}
                      >
                        <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
                          🧠 Reasoning Process ({msg.thoughts.length} {msg.thoughts.length === 1 ? 'step' : 'steps'})
                        </div>
                        <span style={{ fontSize: '16px' }}>
                          {msg.showThoughts ? '▼' : '▶'}
                        </span>
                      </button>
                      {msg.showThoughts && (
                        <div style={{ 
                          padding: '16px',
                          background: 'white',
                          borderTop: '1px solid #e8eaed'
                        }}>
                          {msg.thoughts.map((thought, thoughtIdx) => (
                            <div key={thoughtIdx} style={{ 
                              fontSize: '13px',
                              color: '#5f6368',
                              marginBottom: '8px',
                              paddingLeft: '12px',
                              lineHeight: '1.5',
                              borderLeft: '2px solid #e8eaed',
                              paddingTop: '4px',
                              paddingBottom: '4px'
                            }}>
                              <span style={{ 
                                fontWeight: '500',
                                color: '#1967d2'
                              }}>{thought.agent}:</span> {thought.content}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                  
                  {/* Answer Content */}
                  <div 
                    style={{ 
                      fontSize: '15px',
                      color: '#3c4043',
                      lineHeight: '1.8',
                      fontFamily: 'system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif',
                      letterSpacing: '0.2px',
                      maxWidth: '100%',
                      wordWrap: 'break-word'
                    }}
                    dangerouslySetInnerHTML={{ __html: parseMarkdown(msg.content) }}
                  />

                  {/* Sources */}
                  {msg.sources && msg.sources.length > 0 && (
                    <div style={{ 
                      marginTop: '20px',
                      paddingTop: '18px',
                      borderTop: '1px solid #e8eaed'
                    }}>
                      <div style={{ 
                        fontSize: '12px',
                        color: '#5f6368',
                        fontWeight: '600',
                        marginBottom: '10px',
                        textTransform: 'uppercase',
                        letterSpacing: '0.5px'
                      }}>
                        📄 Referenced Reports
                      </div>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: '10px' }}>
                        {msg.sources.map((source, idx) => (
                          <span key={idx} style={{ 
                            padding: '6px 14px',
                            background: 'linear-gradient(135deg, #f8f9fa 0%, #f1f3f4 100%)',
                            borderRadius: '6px',
                            fontSize: '13px',
                            color: '#3c4043',
                            fontWeight: '500',
                            border: '1px solid #e8eaed',
                            boxShadow: '0 1px 2px rgba(60,64,67,0.1)'
                          }}>
                            {source}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        ))}

        {/* Loading State */}
        {loading && (
          <div 
            style={{ 
              display: 'flex',
              gap: '12px',
              alignItems: 'flex-start',
              animation: 'fadeIn 0.3s ease-out'
            }}>
            <div style={{ 
              width: '32px',
              height: '32px',
              borderRadius: '50%',
              background: 'linear-gradient(45deg, #4285f4, #9334e9)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '16px',
              flexShrink: 0
            }}>
              🤖
            </div>
            <div style={{ 
              padding: '12px 0',
              fontSize: '16px',
              color: '#5f6368',
              display: 'flex',
              alignItems: 'center',
              gap: '8px'
            }}>
              <div style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: '#4285f4',
                animation: 'pulse 1.4s ease-in-out infinite'
              }}></div>
              <div style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: '#4285f4',
                animation: 'pulse 1.4s ease-in-out 0.2s infinite'
              }}></div>
              <div style={{
                width: '8px',
                height: '8px',
                borderRadius: '50%',
                background: '#4285f4',
                animation: 'pulse 1.4s ease-in-out 0.4s infinite'
              }}></div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Fixed Input at Bottom */}
      <div style={{ 
        position: 'fixed',
        bottom: 0,
        left: showSidebar ? '300px' : '0',
        right: 0,
        background: 'linear-gradient(to top, #fafafa 80%, transparent)',
        padding: '24px',
        zIndex: 90,
        transition: 'left 0.3s ease'
      }}>
        {/* Floating Mode Selector */}
        <div style={{
          width: '100%',
          maxWidth: '900px',
          margin: '0 auto 12px auto',
          display: 'flex',
          justifyContent: 'center',
          gap: '8px'
        }}>
          <button
            onClick={() => setQueryMode('compare')}
            style={{
              padding: '8px 20px',
              borderRadius: '20px',
              border: 'none',
              background: queryMode === 'compare' 
                ? 'linear-gradient(135deg, #4285f4, #9334e9)' 
                : 'white',
              color: queryMode === 'compare' ? 'white' : '#5f6368',
              fontSize: '13px',
              fontWeight: '600',
              cursor: 'pointer',
              boxShadow: queryMode === 'compare' 
                ? '0 2px 8px rgba(66, 133, 244, 0.3)' 
                : '0 1px 4px rgba(0,0,0,0.1)',
              transition: 'all 0.2s',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
            onMouseEnter={(e) => {
              if (queryMode !== 'compare') {
                e.currentTarget.style.background = '#f8f9fa';
              }
            }}
            onMouseLeave={(e) => {
              if (queryMode !== 'compare') {
                e.currentTarget.style.background = 'white';
              }
            }}
          >
            <span>🔍</span>
            Compare
          </button>
          <button
            onClick={() => setQueryMode('summarize')}
            style={{
              padding: '8px 20px',
              borderRadius: '20px',
              border: 'none',
              background: queryMode === 'summarize' 
                ? 'linear-gradient(135deg, #4285f4, #9334e9)' 
                : 'white',
              color: queryMode === 'summarize' ? 'white' : '#5f6368',
              fontSize: '13px',
              fontWeight: '600',
              cursor: 'pointer',
              boxShadow: queryMode === 'summarize' 
                ? '0 2px 8px rgba(66, 133, 244, 0.3)' 
                : '0 1px 4px rgba(0,0,0,0.1)',
              transition: 'all 0.2s',
              display: 'flex',
              alignItems: 'center',
              gap: '6px'
            }}
            onMouseEnter={(e) => {
              if (queryMode !== 'summarize') {
                e.currentTarget.style.background = '#f8f9fa';
              }
            }}
            onMouseLeave={(e) => {
              if (queryMode !== 'summarize') {
                e.currentTarget.style.background = 'white';
              }
            }}
          >
            <span>📝</span>
            Summarize
          </button>
        </div>
        
        <div style={{ 
          width: '100%',
          maxWidth: '900px',
          margin: '0 auto',
          display: 'flex',
          alignItems: 'center',
          gap: '12px',
          background: 'white',
          padding: '16px',
          borderRadius: '32px',
          boxShadow: '0 2px 12px rgba(0,0,0,0.08)',
          border: '1px solid #e8eaed'
        }}>
          {/* Mode Badge inside input - only show when mode is selected */}
          {queryMode && (
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: '4px',
              paddingLeft: '4px'
            }}>
              <span style={{
                padding: '4px 12px',
                borderRadius: '12px',
                fontSize: '11px',
                fontWeight: '600',
                background: 'linear-gradient(135deg, #4285f4, #9334e9)',
                color: 'white',
                textTransform: 'uppercase',
                letterSpacing: '0.5px',
                whiteSpace: 'nowrap',
                display: 'flex',
                alignItems: 'center',
                gap: '4px'
              }}>
                {queryMode === 'compare' ? '🔍 Compare' : '📝 Summarize'}
                <button
                  onClick={(e) => {
                    e.stopPropagation();
                    setQueryMode(null);
                  }}
                  style={{
                    background: 'rgba(255, 255, 255, 0.3)',
                    border: 'none',
                    borderRadius: '50%',
                    width: '14px',
                    height: '14px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    cursor: 'pointer',
                    fontSize: '10px',
                    color: 'white',
                    padding: 0,
                    lineHeight: 1
                  }}
                  title="Remove mode"
                >
                  ×
                </button>
              </span>
            </div>
          )}
          
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyPress={(e) => e.key === 'Enter' && !e.shiftKey && handleSend()}
            placeholder={uploadedFiles.length === 0 
              ? "Upload a PDF to start chatting..." 
              : queryMode === 'compare' 
                ? "Compare documents or ask specific questions..." 
                : queryMode === 'summarize'
                  ? "Request a summary of the documents..."
                  : "Ask me anything..."}
            disabled={loading || uploadedFiles.length === 0}
            style={{
              flex: 1,
              padding: '8px 16px',
              fontSize: '16px',
              border: 'none',
              outline: 'none',
              background: 'transparent',
              color: '#3c4043'
            }}
          />
          <button
            onClick={handleSend}
            disabled={loading || !input.trim() || uploadedFiles.length === 0}
            style={{
              width: '40px',
              height: '40px',
              borderRadius: '50%',
              background: (loading || !input.trim() || uploadedFiles.length === 0) 
                ? '#e8eaed' 
                : 'linear-gradient(135deg, #4285f4, #9334e9)',
              color: 'white',
              border: 'none',
              cursor: (loading || !input.trim() || uploadedFiles.length === 0) ? 'not-allowed' : 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontSize: '18px',
              transition: 'all 0.2s',
              flexShrink: 0
            }}
            onMouseEnter={(e) => {
              if (!loading && input.trim() && uploadedFiles.length > 0) {
                e.currentTarget.style.transform = 'scale(1.05)';
                e.currentTarget.style.boxShadow = '0 4px 12px rgba(66, 133, 244, 0.4)';
              }
            }}
            onMouseLeave={(e) => {
              e.currentTarget.style.transform = 'scale(1)';
              e.currentTarget.style.boxShadow = 'none';
            }}
          >
            {loading ? '⏳' : '↑'}
          </button>
        </div>
        <div style={{ 
          textAlign: 'center',
          marginTop: '12px',
          fontSize: '12px',
          color: '#5f6368'
        }}>
          AI can make mistakes. Check important info.
        </div>
      </div>

      <style>{`
        @keyframes fadeIn {
          from { opacity: 0; transform: translateY(10px); }
          to { opacity: 1; transform: translateY(0); }
        }
        @keyframes pulse {
          0%, 100% { opacity: 0.3; transform: scale(1); }
          50% { opacity: 1; transform: scale(1.2); }
        }
        @keyframes slideIn {
          from { opacity: 0; transform: translateX(-20px); }
          to { opacity: 1; transform: translateX(0); }
        }
      `}</style>
      </div>
    </div>
  );
};
