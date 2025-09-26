#!/usr/bin/env python3
"""
Test script to send a simple message to the chat API
"""

import requests
import json

def test_simple_chat():
    """Test sending a simple, harmless message to the chat API"""
    
    url = "http://127.0.0.1:8888/api/chat"
    
    # Test with a very simple, harmless message
    test_message = "Hello, how are you?"
    
    payload = {
        "message": test_message
    }
    
    headers = {
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    print(f"Testing chat API with message: '{test_message}'")
    print(f"URL: {url}")
    print(f"Payload: {json.dumps(payload, indent=2)}")
    
    try:
        response = requests.post(url, json=payload, headers=headers, timeout=10)
        
        print(f"\nResponse Status Code: {response.status_code}")
        print(f"Response Headers: {dict(response.headers)}")
        
        if response.status_code == 200:
            print("✅ SUCCESS: Chat API responded successfully")
            try:
                response_data = response.json()
                print(f"Response Data: {json.dumps(response_data, indent=2)}")
            except:
                print(f"Response Text: {response.text}")
        else:
            print(f"❌ ERROR: Chat API returned status {response.status_code}")
            try:
                error_data = response.json()
                print(f"Error Data: {json.dumps(error_data, indent=2)}")
            except:
                print(f"Error Text: {response.text}")
                
    except requests.exceptions.RequestException as e:
        print(f"❌ REQUEST ERROR: {e}")

if __name__ == "__main__":
    test_simple_chat()