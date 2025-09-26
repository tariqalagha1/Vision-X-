#!/usr/bin/env python3
"""
Test script to verify chat API functionality after WAF fix
"""

import requests
import json

def test_chat_api():
    """Test the chat API endpoint"""
    url = "http://127.0.0.1:8888/api/chat"
    
    # Test data
    test_message = {
        "message": "Hello, this is a test message to verify the chat functionality is working.",
        "conversation_id": "test_conversation",
        "user_id": "test_user"
    }
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    try:
        print("Testing chat API endpoint...")
        print(f"URL: {url}")
        print(f"Message: {test_message['message']}")
        
        response = requests.post(url, json=test_message, headers=headers, timeout=10)
        
        print(f"\nResponse Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        
        if response.status_code == 200:
            response_data = response.json()
            print(f"✅ SUCCESS: Chat API is working!")
            print(f"Response: {response_data.get('response', 'No response field')}")
            print(f"Conversation ID: {response_data.get('conversation_id', 'No conversation_id')}")
            print(f"Timestamp: {response_data.get('timestamp', 'No timestamp')}")
            return True
        else:
            print(f"❌ FAILED: Status code {response.status_code}")
            print(f"Response: {response.text}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f"❌ ERROR: Request failed - {e}")
        return False
    except json.JSONDecodeError as e:
        print(f"❌ ERROR: Invalid JSON response - {e}")
        return False

if __name__ == "__main__":
    print("=" * 60)
    print("CHAT API FUNCTIONALITY TEST")
    print("=" * 60)
    
    success = test_chat_api()
    
    print("\n" + "=" * 60)
    if success:
        print("✅ CHAT API TEST PASSED - Functionality is working correctly!")
    else:
        print("❌ CHAT API TEST FAILED - Issues still exist")
    print("=" * 60)