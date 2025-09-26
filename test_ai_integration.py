#!/usr/bin/env python3
"""
Test script to verify AI integration in HexStrike AI chat interface
Tests various security-related queries to ensure intelligent responses
"""

import requests
import json
import time

# Test configuration
BASE_URL = "http://127.0.0.1:8888"
CHAT_ENDPOINT = f"{BASE_URL}/api/chat"

def test_ai_response(message, test_name):
    """Test AI response for a given message"""
    print(f"\n🧪 Testing: {test_name}")
    print(f"📝 Query: {message}")
    
    try:
        response = requests.post(CHAT_ENDPOINT, 
                               json={"message": message, "conversation_id": "test_ai"},
                               timeout=30)
        
        if response.status_code == 200:
            data = response.json()
            ai_response = data.get('response', 'No response')
            print(f"✅ Status: {response.status_code}")
            print(f"🤖 AI Response: {ai_response}")
            
            # Check if response is intelligent (not placeholder)
            if "placeholder" in ai_response.lower() or "mcp protocol" in ai_response.lower():
                print("❌ Still returning placeholder response!")
                return False
            else:
                print("✅ Intelligent AI response detected!")
                return True
        else:
            print(f"❌ Error: {response.status_code} - {response.text}")
            return False
            
    except Exception as e:
        print(f"❌ Request failed: {str(e)}")
        return False

def main():
    """Run AI integration tests"""
    print("🚀 HexStrike AI Integration Test")
    print("=" * 50)
    
    # Test cases with security-focused queries
    test_cases = [
        ("What is SQL injection?", "Basic Security Question"),
        ("How do I perform directory enumeration?", "Penetration Testing Query"),
        ("What tools are best for bug bounty hunting?", "Bug Bounty Question"),
        ("Explain XSS vulnerabilities", "Web Security Question"),
        ("What is the difference between black box and white box testing?", "Testing Methodology"),
        ("hi", "Simple Greeting"),
        ("what can you do", "Capability Question")
    ]
    
    successful_tests = 0
    total_tests = len(test_cases)
    
    for message, test_name in test_cases:
        if test_ai_response(message, test_name):
            successful_tests += 1
        time.sleep(1)  # Small delay between tests
    
    print("\n" + "=" * 50)
    print(f"📊 Test Results: {successful_tests}/{total_tests} tests passed")
    print(f"🎯 Success Rate: {(successful_tests/total_tests)*100:.1f}%")
    
    if successful_tests == total_tests:
        print("🎉 All tests passed! AI integration is working correctly.")
    elif successful_tests > 0:
        print("⚠️  Partial success. Some AI responses are working.")
    else:
        print("❌ AI integration failed. Still returning placeholder responses.")

if __name__ == "__main__":
    main()